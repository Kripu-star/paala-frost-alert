"""Send and receive WhatsApp messages through Twilio (docs/DECISIONS.md D-27).

One `send_message()` picks the channel (D-15): a demo recipient never reaches
the network, only a real one is sent through Twilio's REST API.

Twilio rules that shape this module:
- Both numbers carry a `whatsapp:` prefix.
- Outside the 24-hour window that opens when the farmer last wrote to us, only a
  pre-approved Content template (`ContentSid`, HX...) may be sent. Inside it,
  free text and media (the MP3 voice note, D-16) are allowed.
- Media must be at a public URL Twilio can fetch (e.g. a presigned S3 URL).
- Inbound messages arrive as form posts signed with X-Twilio-Signature.

Standard library only, like the rest of the backend.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from enum import Enum
from xml.sax.saxutils import escape

API_BASE = "https://api.twilio.com/2010-04-01"
WHATSAPP_PREFIX = "whatsapp:"


class MessengerError(RuntimeError):
    """Twilio refused or could not be reached."""


@dataclass(frozen=True)
class TwilioConfig:
    account_sid: str
    auth_token: str
    from_number: str  # whatsapp:+1...

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "TwilioConfig":
        env = os.environ if env is None else env
        missing = [k for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM")
                   if not env.get(k)]
        if missing:
            raise MessengerError(f"Missing settings: {', '.join(missing)}")
        return cls(env["TWILIO_ACCOUNT_SID"], env["TWILIO_AUTH_TOKEN"],
                   whatsapp_address(env["TWILIO_WHATSAPP_FROM"]))


@dataclass(frozen=True)
class Recipient:
    phone: str      # E.164, e.g. +919812345678
    is_demo: bool   # demo farmers never get a real message (D-15)


@dataclass(frozen=True)
class SendResult:
    channel: str            # "whatsapp" or "demo"
    to: str
    message_sid: str | None
    status: str | None
    params: dict[str, str]  # what was (or would have been) sent


def whatsapp_address(phone: str) -> str:
    """'+9198...' or 'whatsapp:+9198...' -> 'whatsapp:+9198...'."""
    phone = phone.strip()
    if phone.startswith(WHATSAPP_PREFIX):
        phone = phone[len(WHATSAPP_PREFIX):]
    if not re.fullmatch(r"\+[1-9]\d{6,14}", phone):
        raise ValueError(f"Not an E.164 phone number: {phone!r}")
    return WHATSAPP_PREFIX + phone


def build_params(to: str, from_: str, *, body: str | None = None,
                 media_url: str | None = None, content_sid: str | None = None,
                 content_variables: dict[str, str] | None = None) -> dict[str, str]:
    """Form fields for POST .../Messages.json. A template excludes free text and media."""
    if content_sid and (body or media_url):
        raise ValueError("Send either a template (content_sid) or body/media, not both")
    if not (content_sid or body or media_url):
        raise ValueError("Nothing to send")
    params = {"To": whatsapp_address(to), "From": whatsapp_address(from_)}
    if content_sid:
        params["ContentSid"] = content_sid
        if content_variables:
            params["ContentVariables"] = json.dumps(content_variables, ensure_ascii=False)
    if body:
        params["Body"] = body
    if media_url:
        params["MediaUrl"] = media_url
    return params


def _post_twilio(cfg: TwilioConfig, params: dict[str, str], timeout: float = 15,
                 resource: str = "Messages") -> dict:
    url = f"{API_BASE}/Accounts/{cfg.account_sid}/{resource}.json"
    data = urllib.parse.urlencode(params).encode("utf-8")
    auth = base64.b64encode(f"{cfg.account_sid}:{cfg.auth_token}".encode()).decode()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"Basic {auth}",
        "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(detail)
            detail = f"{err.get('code')}: {err.get('message')}"
        except json.JSONDecodeError:
            pass
        raise MessengerError(f"Twilio HTTP {e.code} ({detail})") from e
    except urllib.error.URLError as e:
        raise MessengerError(f"Twilio unreachable: {e.reason}") from e


def send_message(recipient: Recipient, *, body: str | None = None,
                 media_url: str | None = None, content_sid: str | None = None,
                 content_variables: dict[str, str] | None = None,
                 config: TwilioConfig | None = None, post=_post_twilio) -> SendResult:
    """Send one WhatsApp message, or for a demo recipient only describe it.

    The caller stores the result (DynamoDB) in both cases.
    """
    if recipient.is_demo:
        from_ = config.from_number if config else "whatsapp:+10000000000"
        params = build_params(recipient.phone, from_, body=body, media_url=media_url,
                              content_sid=content_sid, content_variables=content_variables)
        return SendResult("demo", params["To"], None, "demo", params)

    cfg = config or TwilioConfig.from_env()
    params = build_params(recipient.phone, cfg.from_number, body=body, media_url=media_url,
                          content_sid=content_sid, content_variables=content_variables)
    resp = post(cfg, params)
    return SendResult("whatsapp", params["To"], resp.get("sid"), resp.get("status"), params)


# --- Phone calls ---------------------------------------------------------------

def phone_number(phone: str) -> str:
    """'whatsapp:+9198...' or '+9198...' -> '+9198...' (calls take plain E.164)."""
    return whatsapp_address(phone)[len(WHATSAPP_PREFIX):]


def place_call(recipient: Recipient, twiml_url: str, *, config: TwilioConfig | None = None,
               post=_post_twilio, from_number: str | None = None) -> SendResult:
    """Ring the farmer; Twilio then fetches `twiml_url` for what to play.

    Only To, From and Url are sent: Twilio trial accounts refuse inline TwiML
    and most optional call parameters. A demo recipient is never called.
    `from_number` overrides the caller ID: on a trial each verified phone has its own
    assigned Twilio number, and calls must come from that one (error 573003).
    """
    if recipient.is_demo:
        params = {"To": phone_number(recipient.phone), "From": "+10000000000", "Url": twiml_url}
        return SendResult("demo", params["To"], None, "demo", params)
    cfg = config or TwilioConfig.from_env()
    params = {"To": phone_number(recipient.phone),
              "From": phone_number(from_number) if from_number else
                      (os.environ.get("TWILIO_VOICE_FROM") or phone_number(cfg.from_number)),
              "Url": twiml_url}
    resp = post(cfg, params, resource="Calls")
    return SendResult("voice", params["To"], resp.get("sid"), resp.get("status"), params)


def voice_token_params() -> dict[str, str]:
    """{"t": token} for every voice URL we hand to Twilio. The trial account doesn't sign
    its webhook requests, so the voice routes accept this token instead (with an account
    check). Empty when no token is configured."""
    token = os.environ.get("VOICE_WEBHOOK_TOKEN", "")
    return {"t": token} if token else {}


def voice_route_url(base: str, path: str, alert_id: str, lang: str, digest: str) -> str:
    """URL of a voice route; the audio is named by its digest, never by a link."""
    query = urllib.parse.urlencode({"id": alert_id, "lang": lang, "a": digest, **voice_token_params()})
    return f"{base.rstrip('/')}{path}?{query}"


def voice_twiml(audio_url: str, gather_url: str, retry_prompt: str | None = None) -> str:
    """Play the voice note, then wait for one key: 1 done, 2 not done."""
    inner = (f"<Say language=\"hi-IN\" voice=\"Polly.Aditi\">{escape(retry_prompt)}</Say>"
             if retry_prompt else f"<Play>{escape(audio_url)}</Play>")
    return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
            f'<Gather numDigits="1" timeout="10" action="{escape(gather_url, {chr(34): "&quot;"})}" method="POST">'
            f"{inner}</Gather></Response>")


def say_twiml(text: str, lang: str = "hi") -> str:
    language = "hi-IN" if lang == "hi" else "en-IN"
    return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
            f'<Say language="{language}" voice="Polly.Aditi">{escape(text)}</Say>'
            "<Hangup/></Response>")


def parse_digit(digits: str | None) -> Reply:
    d = (digits or "").strip()[:1]
    return {"1": Reply.DONE, "2": Reply.NOT_DONE}.get(d, Reply.UNKNOWN)


# --- Inbound -----------------------------------------------------------------

def twilio_signature(auth_token: str, url: str, params: dict[str, str]) -> str:
    """Twilio's request signature: HMAC-SHA1 over the URL plus sorted key+value pairs."""
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def is_valid_signature(auth_token: str, url: str, params: dict[str, str],
                       signature: str | None) -> bool:
    if not signature:
        return False
    return hmac.compare_digest(twilio_signature(auth_token, url, params), signature)


class Reply(str, Enum):
    DONE = "done"
    NOT_DONE = "not_done"
    UNKNOWN = "unknown"


_NOT_DONE = re.compile(r"\b(not\s*done|no|nahi|nahin|2)\b|नहीं|नही")
_DONE = re.compile(r"\b(done|yes|haan|han|ho\s*gaya|kar\s*diya|1)\b|हो गया|हाँ|हां|कर दिया")


def parse_reply(text: str | None) -> Reply:
    """Map a farmer's reply to done / not done. 'Not done' is checked first."""
    t = (text or "").strip().lower()
    if not t:
        return Reply.UNKNOWN
    if _NOT_DONE.search(t):
        return Reply.NOT_DONE
    if _DONE.search(t):
        return Reply.DONE
    return Reply.UNKNOWN


def twiml(message: str | None = None) -> str:
    """A TwiML response; empty when the reply is sent later through the REST API."""
    if not message:
        return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            f"<Response><Message>{escape(message)}</Message></Response>")
