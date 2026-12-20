"""WhatsApp through the 360dialog sandbox (docs/DECISIONS.md D-31).

The sandbox speaks Meta's Cloud API message format and needs no Meta business
account: one key, tied to one recipient (the tester's own number), up to 25
messages. Free-form text is allowed. Selected when D360_API_KEY is set.

Docs: https://docs.360dialog.com/docs/waba-messaging/sandbox
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

BASE_URL = os.environ.get("D360_BASE_URL", "https://waba-sandbox.360dialog.io")


class D360Error(RuntimeError):
    """360dialog refused or could not be reached."""


def _digits(phone: str) -> str:
    return phone.removeprefix("whatsapp:").lstrip("+").strip()


def _post(path: str, body: dict, key: str, timeout: float = 15) -> dict:
    req = urllib.request.Request(
        BASE_URL + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "D360-API-KEY": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        raise D360Error(f"360dialog HTTP {e.code} ({e.read().decode('utf-8', 'replace')[:200]})") from e
    except urllib.error.URLError as e:
        raise D360Error(f"360dialog unreachable: {e.reason}") from e


def text_body(to: str, text: str) -> dict:
    return {"messaging_product": "whatsapp", "recipient_type": "individual",
            "to": _digits(to), "type": "text", "text": {"body": text}}


def audio_body(to: str, link: str) -> dict:
    return {"messaging_product": "whatsapp", "recipient_type": "individual",
            "to": _digits(to), "type": "audio", "audio": {"link": link}}


MAX_BUTTON_BODY = 1024  # WhatsApp limit for an interactive message body


def interactive_body(to: str, text: str, buttons) -> dict:
    """Text with up to three reply buttons: (id, title) pairs, titles <= 20 characters."""
    return {"messaging_product": "whatsapp", "recipient_type": "individual",
            "to": _digits(to), "type": "interactive",
            "interactive": {"type": "button", "body": {"text": text},
                            "action": {"buttons": [{"type": "reply", "reply": {"id": i, "title": t}}
                                                   for i, t in buttons]}}}


def send(body: dict, key: str | None = None, post=_post) -> str | None:
    """Send one message; returns the message id."""
    key = key or os.environ["D360_API_KEY"]
    resp = post("/v1/messages", body, key)
    msgs = resp.get("messages") or [{}]
    return msgs[0].get("id")


def set_webhook(url: str, key: str | None = None, post=_post) -> dict:
    return post("/v1/configs/webhook", {"url": url}, key or os.environ["D360_API_KEY"])


def inbound_replies(payload: dict) -> list[tuple[str, str, str, str | None]]:
    """(from, message id, text, button id) for every inbound text or button tap."""
    out = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for m in (change.get("value") or {}).get("messages", []) or []:
                sender, mid, kind = m.get("from") or m.get("from_user_id") or "", m.get("id", ""), m.get("type")
                if kind == "text":
                    out.append((sender, mid, (m.get("text") or {}).get("body", ""), None))
                elif kind == "interactive":
                    r = (m.get("interactive") or {}).get("button_reply") or {}
                    out.append((sender, mid, r.get("title", ""), r.get("id")))
                elif kind == "button":  # quick reply on a template
                    b = m.get("button") or {}
                    out.append((sender, mid, b.get("text", ""), b.get("payload")))
    return out


def inbound_texts(payload: dict) -> list[tuple[str, str, str]]:
    return [(f, i, t) for f, i, t, _ in inbound_replies(payload)]
