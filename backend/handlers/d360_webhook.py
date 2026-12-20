"""Lambda: 360dialog sandbox webhook (POST /webhook/d360?t=<token>), D-31.

The sandbox does not sign its webhooks, so the URL carries a random token
(D360_WEBHOOK_TOKEN, kept in Secrets Manager) and requests without it are
refused. Reads the farmer's done / not done reply, stores it, and answers on
WhatsApp.
"""

from __future__ import annotations

import base64
import hmac
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services import d360  # noqa: E402
from services.messenger import Reply, parse_reply  # noqa: E402
from services.secrets import load_twilio_env  # noqa: E402

ACK = {
    Reply.DONE: "धन्यवाद। आपका जवाब दर्ज हुआ: हो गया ✅ (Thank you. Saved: done.)",
    Reply.NOT_DONE: "धन्यवाद। आपका जवाब दर्ज हुआ: नहीं हो पाया। (Thank you. Saved: not done.)",
    Reply.UNKNOWN: None,  # don't spend sandbox messages on chatter
}


def _ok(status: int = 200) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": "{}"}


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

    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    for sender, msg_id, text, button in d360.inbound_replies(payload):
        reply = Reply(button) if button in ("done", "not_done") else parse_reply(text)
        print(json.dumps({"event": "whatsapp_reply", "provider": "360dialog", "reply": reply.value}))
        if os.environ.get("ALERTS_TABLE"):
            import boto3
            boto3.resource("dynamodb").Table(os.environ["ALERTS_TABLE"]).put_item(Item={
                "alert_id": f"reply-{msg_id or now.strftime('%Y%m%d%H%M%S')}", "kind": "reply",
                "created_at": now.strftime("%Y-%m-%dT%H:%M"), "phone": "+" + sender.lstrip("+"),
                "reply": reply.value, "text": text[:500], "provider": "360dialog",
                "via": "button" if button else "text"})
        if ACK[reply] and os.environ.get("D360_API_KEY"):
            try:
                d360.send(d360.text_body(sender, ACK[reply]))
            except d360.D360Error as e:
                print(json.dumps({"event": "ack_failed", "detail": str(e)[:200]}))
    return _ok()
