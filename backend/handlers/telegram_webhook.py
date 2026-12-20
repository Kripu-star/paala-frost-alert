"""Lambda: Telegram bot webhook (POST /webhook/telegram), D-35.

The open test line: anyone can open @PaalaSahayakBot and run the same setup
conversation and alerts as the WhatsApp bot. Telegram sends the secret given
to setWebhook in X-Telegram-Bot-Api-Secret-Token; anything else is refused.

/demo sends the real alert for the night of 13 January 2026 (Ganganagar)
straight away, so nobody has to wait for a frost night to see one.
"""

from __future__ import annotations

import base64
import hmac
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from handlers import nightly  # noqa: E402
from handlers.d360_webhook import _config, live_check  # noqa: E402
from services import onboarding, telegram  # noqa: E402
from services.secrets import load_twilio_env  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
DEMO_SCENARIO = "ganganagar-2026-01-13"
# Used by /demo before the user has set up a field.
DEMO_DEFAULTS = {"lat": "29.92", "lon": "73.88", "crop": "mustard", "stage": "flowering",
                 "place": "Sri Ganganagar"}
DEMO_HINT = {"hi": "🧪 असली अलर्ट देखने के लिए /demo भेजें: 13 जनवरी 2026 की पाले की रात, श्रीगंगानगर।",
             "en": "🧪 Send /demo to see a real alert: the frost night of 13 January 2026, Sri Ganganagar."}


def _ok(status: int = 200) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": "{}"}


def _tables():
    import boto3
    db = boto3.resource("dynamodb")
    return db.Table(os.environ["SUBSCRIBERS_TABLE"]), db.Table(os.environ["ALERTS_TABLE"])


def _send_all(bodies: list[dict]) -> bool:
    for body in bodies:
        try:
            telegram.send(body)
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"event": "telegram_send_failed", "detail": str(e)[:200]}))
            return False
    return True


def demo(farmer: dict | None, key: str, now: datetime, alerts) -> None:
    """Send the 13 January 2026 replay alert to this chat now."""
    sub = {**DEMO_DEFAULTS, "lang": "hi", **(farmer or {}), "phone": key}
    if not all(sub.get(k) for k in ("lat", "lon", "crop", "stage")):
        sub.update(DEMO_DEFAULTS)
    rec = nightly.check_subscriber(sub, _config(), DEMO_SCENARIO, now)
    if rec.get("level") != "alert":
        # Right: that night stayed above the danger level for this stage. Say so, then
        # show the alert a flowering crop got.
        quiet = {"hi": "उस रात आपकी फसल की इस अवस्था के लिए तापमान खतरे से ऊपर था, इसलिए पाला चुप "
                       "रहता। फूल वाली सरसों को यह चेतावनी गई थी:",
                 "en": "That night stayed above the danger level for your crop's stage, so Paala "
                       "would have stayed quiet. This is the alert a flowering crop got:"}
        telegram.send({"to": key, "type": "text",
                       "text": {"body": quiet.get(sub.get("lang"), quiet["en"])}})
        rec = nightly.check_subscriber({**sub, "stage": "flowering"}, _config(), DEMO_SCENARIO, now)
    rec["kind"] = "demo"
    alerts.put_item(Item=json.loads(json.dumps(rec), parse_float=str))
    print(json.dumps({"event": "telegram_demo", "level": rec.get("level"),
                      "result": rec.get("text_result", {}).get("status")}))


def handler(event: dict, context=None) -> dict:
    load_twilio_env()
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    expected = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    given = headers.get("x-telegram-bot-api-secret-token", "")
    if not expected or not hmac.compare_digest(expected, given):
        return _ok(403)
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        msg = telegram.inbound(json.loads(raw))
    except (ValueError, KeyError, TypeError):
        return _ok(200)  # malformed update: acknowledge so Telegram doesn't retry it
    if not msg:
        return _ok(200)
    if msg.get("callback_id"):
        try:
            telegram.call("answerCallbackQuery", {"callback_query_id": msg["callback_id"]})
        except Exception:  # noqa: BLE001 - only stops the button's spinner
            pass

    subscribers, alerts = _tables()
    now_dt = datetime.now(IST)
    now = now_dt.strftime("%Y-%m-%dT%H:%M")
    farmer = subscribers.get_item(Key={"phone": msg["from"]}).get("Item")
    if farmer and msg["id"] and farmer.get("last_msg_id") == msg["id"]:
        return _ok(200)  # Telegram delivered the same update again

    if msg["text"].split("@")[0] == "/demo":
        demo(farmer, msg["from"], now_dt, alerts)
        return _ok(200)

    before = farmer
    farmer, outbound, reply = onboarding.handle(farmer, msg, _config(), live_check, now)
    if reply:
        alerts.put_item(Item={"alert_id": f"reply-tg-{msg['id']}-{now_dt:%H%M%S}", "kind": "demo_reply" if reply.get("demo") else "reply",
                              "created_at": now, "phone": msg["from"], "provider": "telegram",
                              **reply})
    just_set_up = bool(farmer) and farmer.get("step") == "done" and (before or {}).get("step") != "done"
    if just_set_up:
        lang = farmer.get("lang", "hi")
        outbound.append({"to": msg["from"], "type": "text",
                         "text": {"body": DEMO_HINT.get(lang, DEMO_HINT["en"])}})
    if farmer is not None and (_send_all(outbound) or before is None):
        farmer["last_msg_id"] = msg["id"]
        subscribers.put_item(Item=farmer)
    elif farmer is None:
        _send_all(outbound)
    print(json.dumps({"event": "telegram_conversation", "step": (farmer or {}).get("step"),
                      "reply": reply and reply["reply"]}))
    return _ok(200)
