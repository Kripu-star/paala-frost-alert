"""Telegram: the open test line, so anyone (judges included) can try the real bot (D-35).

Farmers are reached by phone call and WhatsApp; Telegram runs the very same
conversation (services/onboarding.py) and alerts, with no approval or tester
list. A Telegram user is stored under the key "tg:<chat id>".

Paala builds every message in WhatsApp's format (services/d360.py); this module
turns those into Telegram Bot API calls: buttons and list rows become inline
keyboard buttons, audio goes by URL, and taps come back as callback queries.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API = "https://api.telegram.org/bot{token}/{method}"
PREFIX = "tg:"


class TelegramError(RuntimeError):
    """Telegram refused or could not be reached."""


def is_telegram(key: str) -> bool:
    return str(key).startswith(PREFIX)


def chat_id(key: str) -> str:
    return str(key).removeprefix(PREFIX)


def call(method: str, payload: dict, token: str | None = None, timeout: float = 15) -> dict:
    token = token or os.environ["TELEGRAM_BOT_TOKEN"]
    req = urllib.request.Request(API.format(token=token, method=method),
                                 data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise TelegramError(f"Telegram HTTP {e.code} ({e.read().decode('utf-8', 'replace')[:200]})") from e
    except urllib.error.URLError as e:
        raise TelegramError(f"Telegram unreachable: {e.reason}") from e


def to_telegram(body: dict) -> tuple[str, dict]:
    """A WhatsApp-format message body -> (Bot API method, payload)."""
    cid = chat_id(body["to"])
    kind = body.get("type")
    if kind == "text":
        return "sendMessage", {"chat_id": cid, "text": body["text"]["body"]}
    if kind == "audio":
        return "sendAudio", {"chat_id": cid, "audio": body["audio"]["link"],
                             "title": "Paala", "performer": "Paala Sahayak"}
    if kind == "interactive":
        i = body["interactive"]
        if i["type"] == "button":
            rows = [[{"text": b["reply"]["title"], "callback_data": b["reply"]["id"]}]
                    for b in i["action"]["buttons"]]
        else:  # list: one button per row
            rows = [[{"text": r["title"], "callback_data": r["id"]}]
                    for sec in i["action"]["sections"] for r in sec["rows"]]
        return "sendMessage", {"chat_id": cid, "text": i["body"]["text"],
                               "reply_markup": {"inline_keyboard": rows}}
    raise ValueError(f"Unsupported message type {kind!r}")


def send(body: dict, post=call) -> str | None:
    method, payload = to_telegram(body)
    resp = post(method, payload)
    return str((resp.get("result") or {}).get("message_id", "")) or None


def inbound(update: dict) -> dict | None:
    """A Telegram update -> Paala's inbound message {from, id, type, text, choice, location}."""
    if "callback_query" in update:
        q = update["callback_query"]
        cid = (q.get("message") or {}).get("chat", {}).get("id") or q.get("from", {}).get("id")
        return {"from": f"{PREFIX}{cid}", "id": f"cb{q.get('id', '')}", "type": "interactive",
                "text": "", "choice": q.get("data"), "location": None, "callback_id": q.get("id")}
    m = update.get("message") or update.get("edited_message")
    if not m:
        return None
    msg = {"from": f"{PREFIX}{m['chat']['id']}", "id": f"m{m.get('message_id', '')}",
           "type": "text", "text": "", "choice": None, "location": None}
    if "location" in m:
        loc = m["location"]
        msg.update(type="location", location=(loc.get("latitude"), loc.get("longitude"), ""))
    else:
        text = (m.get("text") or "").strip()
        if text.split("@")[0] in ("/start", "/help"):
            text = "नमस्ते"
        msg["text"] = text
    return msg
