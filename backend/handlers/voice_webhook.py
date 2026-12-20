"""Lambda: Twilio voice call routes.

Alert call (placed by the nightly job):
POST /voice/alert     Twilio fetches this when the farmer picks up: play the
                      Hindi voice note, then wait for 1 (done) or 2 (not done).
POST /voice/reply     The key pressed; stored like a WhatsApp reply.
Both carry ?id=<alert_id>&lang=<hi|en>&a=<audio digest>. The audio is named by
its digest, never by a URL, so these routes only ever play our own notes.

Missed-call sign-up:
POST /voice/incoming  A farmer calls our number. The call is rejected as busy
                      (so it costs them nothing) and this Lambda invokes itself
                      asynchronously to call them back a few seconds later.
POST /voice/signup    The call-back's menu, one step per request:
                      ?step=start|crop|stage|pin, choices so far in the query.

Every HTTP request must carry a valid X-Twilio-Signature.
"""

from __future__ import annotations

import base64
import hmac
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.messages import KEYPAD_PROMPT  # noqa: E402
from services.messenger import (  # noqa: E402
    Reply, is_valid_signature, parse_digit, say_twiml, twiml, voice_route_url, voice_twiml,
)
from services.secrets import load_twilio_env  # noqa: E402

from handlers import signup_flow as signup  # noqa: E402

THANKS = {
    Reply.DONE: {"hi": "धन्यवाद। आपका जवाब दर्ज हो गया: काम हो गया।",
                 "en": "Thank you. Your reply is saved: done."},
    Reply.NOT_DONE: {"hi": "धन्यवाद। आपका जवाब दर्ज हो गया: काम नहीं हुआ।",
                     "en": "Thank you. Your reply is saved: not done."},
}
DIGEST = re.compile(r"[0-9a-f]{20}")


def _xml(status: int, body: str) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "text/xml"}, "body": body}


def _form(event: dict) -> dict[str, str]:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    return dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))


def api_base(event: dict | None = None) -> str:
    """Public base URL of the API, as Twilio sees it."""
    if os.environ.get("PUBLIC_API_URL"):
        return os.environ["PUBLIC_API_URL"].rstrip("/")
    event = event or {}
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    host = headers.get("host") or (event.get("requestContext") or {}).get("domainName", "")
    return f"https://{host}"


def _valid_url_token(event: dict, params: dict) -> bool:
    """Twilio's trial "Try out Voice" custom webhook sends no X-Twilio-Signature, so the
    inbound-call URL carries a secret token (VOICE_WEBHOOK_TOKEN) instead, and the request
    must come from our own Twilio account. Calls we place ourselves stay signature-checked."""
    expected = os.environ.get("VOICE_WEBHOOK_TOKEN", "")
    given = (event.get("queryStringParameters") or {}).get("t", "")
    account = os.environ.get("TWILIO_ACCOUNT_SID", "")
    return bool(expected and account and hmac.compare_digest(expected, given)
                and params.get("AccountSid") == account)


def _signed_url(event: dict) -> str:
    path = event.get("rawPath") or event.get("path") or ""
    query = event.get("rawQueryString") or ""
    return f"{api_base(event)}{path}" + (f"?{query}" if query else "")


def _store(alert_id: str, params: dict, reply: Reply) -> None:
    if not os.environ.get("ALERTS_TABLE"):
        return
    import boto3
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    boto3.resource("dynamodb").Table(os.environ["ALERTS_TABLE"]).put_item(Item={
        "alert_id": f"reply-{params.get('CallSid', now.strftime('%Y%m%d%H%M%S'))}",
        # A key press on a replay / demo call is kept apart from real replies.
        "kind": "demo_reply" if alert_id.startswith(("replay-", "demo-")) else "reply",
        "channel": "voice", "created_at": now.strftime("%Y-%m-%dT%H:%M"),
        "phone": params.get("To", ""), "reply": reply.value, "for_alert": alert_id,
    })


def handler(event: dict, context=None) -> dict:
    load_twilio_env()
    if "callback" in event:  # our own async invoke from /voice/incoming
        return signup.call_back(event["callback"], from_number=event.get("from", ""))
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    params = _form(event)
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    if not token or not (is_valid_signature(token, _signed_url(event), params,
                                            headers.get("x-twilio-signature"))
                         or _valid_url_token(event, params)):
        # No secrets here: which URL we checked, whether a signature came, which fields.
        print(json.dumps({"event": "signature_rejected", "checked_url": _signed_url(event),
                          "has_signature": bool(headers.get("x-twilio-signature")),
                          "has_token": bool(token), "fields": sorted(params)[:30],
                          "account_match": params.get("AccountSid", "")[-4:] == os.environ.get(
                              "TWILIO_ACCOUNT_SID", "")[-4:],
                          "host": headers.get("host"), "user_agent": headers.get("user-agent", "")[:60]}))
        return _xml(403, twiml())

    path = event.get("rawPath") or event.get("path") or ""
    query = event.get("queryStringParameters") or {}
    if path.endswith("/voice/incoming"):
        return _xml(200, signup.incoming(params.get("From", ""), called=params.get("To", "")))
    if path.endswith("/voice/signup"):
        return _xml(200, signup.step(api_base(event), query, params))

    alert_id, digest = query.get("id", ""), query.get("a", "")
    lang = query.get("lang") if query.get("lang") in KEYPAD_PROMPT else "hi"
    if not DIGEST.fullmatch(digest):
        return _xml(400, twiml())
    base = api_base(event)
    reply_url = voice_route_url(base, "/voice/reply", alert_id, lang, digest)

    if path.endswith("/voice/alert"):
        from services.voice import presigned_url
        audio = presigned_url(f"audio/{lang}/{digest}.mp3")
        return _xml(200, voice_twiml(audio, reply_url))

    reply = parse_digit(params.get("Digits"))
    print(json.dumps({"event": "voice_reply", "call_sid": params.get("CallSid"),
                      "alert_id": alert_id, "reply": reply.value}))
    if reply is Reply.UNKNOWN:
        return _xml(200, voice_twiml("", reply_url, retry_prompt=KEYPAD_PROMPT[lang]))
    _store(alert_id, params, reply)
    return _xml(200, say_twiml(THANKS[reply][lang], lang))
