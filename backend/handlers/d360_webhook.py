"""Lambda: 360dialog sandbox webhook (POST /webhook/d360?t=<token>), D-31, D-32.

The sandbox does not sign its webhooks, so the URL carries a random token
(D360_WEBHOOK_TOKEN, kept in Secrets Manager) and requests without it are
refused. Every inbound message goes through the farmer conversation
(services/onboarding.py): setup on first contact, then replies to alerts.
Each farmer is one record in the subscribers table, keyed by phone number.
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

from services import d360, onboarding  # noqa: E402
from services.crops import load_config  # noqa: E402
from services.forecast import fetch_live, night_window, parse_hourly  # noqa: E402
from services.frost_rule import assess  # noqa: E402
from services.messages import when_phrase  # noqa: E402
from services.secrets import load_twilio_env  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
_CONFIG = None


def _config():
    global _CONFIG
    if _CONFIG is None:
        for p in (ROOT / "data", ROOT.parent / "data"):
            if (p / "crops.yaml").exists():
                _CONFIG = load_config(p / "crops.yaml")
                break
    return _CONFIG


def _ok(status: int = 200) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": "{}"}


def live_check(farmer: dict):
    """Tonight's decision for a freshly set-up farmer: (level, min temp, when) or None."""
    try:
        cfg = _config()
        now = datetime.now(IST)
        night_of = now.date() - timedelta(days=1) if now.hour < cfg.rule.night_end_hour else now.date()
        night = night_window(parse_hourly(fetch_live(float(farmer["lat"]), float(farmer["lon"]))),
                             night_of, cfg.rule.night_start_hour, cfg.rule.night_end_hour)
        a = assess(night, cfg.crop(farmer["crop"]), farmer["stage"], cfg.rule)
        lang = farmer.get("lang", "hi")
        # Time phrases exist in Hindi and English; other languages get English, translated
        # with the rest of the sentence.
        return a.level.value, a.min_temp_c, when_phrase(a.min_temp_time, lang if lang in ("hi", "en") else "en")
    except Exception as e:  # noqa: BLE001 - setup must finish even without a forecast
        print(json.dumps({"event": "live_check_failed", "type": type(e).__name__}))
        return None


def _tables():
    import boto3
    db = boto3.resource("dynamodb")
    return db.Table(os.environ["SUBSCRIBERS_TABLE"]), db.Table(os.environ["ALERTS_TABLE"])


def handler(event: dict, context=None) -> dict:
    load_twilio_env()
    expected = os.environ.get("D360_WEBHOOK_TOKEN", "")
    given = (event.get("queryStringParameters") or {}).get("t", "")
    if not expected or not hmac.compare_digest(expected, given):
        return _ok(403)
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        payload = json.loads(raw)
    except ValueError:
        return _ok(400)

    subscribers, alerts = _tables()
    now = datetime.now(IST).strftime("%Y-%m-%dT%H:%M")
    for msg in d360.inbound_messages(payload):
        farmer = subscribers.get_item(Key={"phone": msg["from"]}).get("Item")
        if farmer and msg["id"] and farmer.get("last_msg_id") == msg["id"]:
            continue  # 360dialog delivered the same message again
        before = farmer
        farmer, outbound, reply = onboarding.handle(farmer, msg, _config(), live_check, now)
        if reply:  # a done / not done answer is data, kept even if the thank-you fails
            alerts.put_item(Item={"alert_id": f"reply-{msg['id'] or now}", "kind": "demo_reply" if reply.get("demo") else "reply",
                                  "created_at": now, "phone": msg["from"], "provider": "360dialog",
                                  **reply})
        sent_all = True
        for body in outbound:
            try:
                d360.send(body)
            except d360.D360Error as e:
                print(json.dumps({"event": "send_failed", "detail": str(e)[:200]}))
                sent_all = False
                break
        # Move the conversation on only if the farmer actually saw the next question.
        if farmer is not None and (sent_all or before is None):
            farmer["last_msg_id"] = msg["id"]
            subscribers.put_item(Item=farmer)
        print(json.dumps({"event": "conversation", "step": (farmer or {}).get("step"), "type": msg["type"],
                          "reply": reply and reply["reply"], "saved": sent_all}))
    return _ok()
