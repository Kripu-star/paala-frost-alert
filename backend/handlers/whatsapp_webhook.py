"""Lambda: Twilio WhatsApp webhook (POST /webhook/whatsapp).

Checks X-Twilio-Signature, reads the farmer's done / not done reply, stores it
in the alerts table (when ALERTS_TABLE is set) and answers with TwiML.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.messenger import Reply, is_valid_signature, parse_reply, twiml  # noqa: E402
from services.secrets import load_twilio_env  # noqa: E402

ACK = {
    Reply.DONE: "Thank you. Your reply is saved: done.",
    Reply.NOT_DONE: "Thank you. Your reply is saved: not done.",
    Reply.UNKNOWN: "Please reply DONE if you took the action, or NOT DONE if you did not.",
}


def _xml(status: int, body: str) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "text/xml"}, "body": body}


def _form(event: dict) -> dict[str, str]:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    return {k: v for k, v in urllib.parse.parse_qsl(raw, keep_blank_values=True)}


def _public_url(event: dict) -> str:
    """The URL Twilio signed. Set TWILIO_WEBHOOK_URL when behind a proxy or custom domain."""
    if os.environ.get("TWILIO_WEBHOOK_URL"):
        return os.environ["TWILIO_WEBHOOK_URL"]
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    ctx = event.get("requestContext") or {}
    path = event.get("rawPath") or event.get("path") or ""
    stage = ctx.get("stage")
    if stage and stage != "$default" and not path.startswith(f"/{stage}"):
        path = f"/{stage}{path}"
    return f"https://{headers.get('host', ctx.get('domainName', ''))}{path}"


def _store(params: dict, reply: Reply) -> None:
    if not os.environ.get("ALERTS_TABLE"):
        return
    import boto3
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    boto3.resource("dynamodb").Table(os.environ["ALERTS_TABLE"]).put_item(Item={
        "alert_id": f"reply-{params.get('MessageSid', now.strftime('%Y%m%d%H%M%S'))}",
        "kind": "reply", "created_at": now.strftime("%Y-%m-%dT%H:%M"),
        "phone": params.get("From", "").removeprefix("whatsapp:"),
        "reply": reply.value, "text": (params.get("Body") or "")[:500],
    })


def handler(event: dict, context=None) -> dict:
    load_twilio_env()
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    params = _form(event)
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if not token or not is_valid_signature(token, _public_url(event), params,
                                           headers.get("x-twilio-signature")):
        return _xml(403, twiml())

    reply = parse_reply(params.get("Body"))
    print(json.dumps({"event": "whatsapp_reply", "message_sid": params.get("MessageSid"),
                      "reply": reply.value}))
    _store(params, reply)
    return _xml(200, twiml(ACK[reply]))
