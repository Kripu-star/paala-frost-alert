import json

import pytest

from handlers import telegram_webhook as tw
from services import d360, telegram

KEY = "tg:12345"


def test_buttons_and_lists_become_inline_keyboards():
    m, p = telegram.to_telegram(d360.interactive_body(KEY, "Pick", [("done", "✅ हो गया"), ("not_done", "❌")]))
    assert m == "sendMessage" and p["chat_id"] == "12345"
    assert p["reply_markup"]["inline_keyboard"][0] == [{"text": "✅ हो गया", "callback_data": "done"}]
    m, p = telegram.to_telegram(d360.list_body(KEY, "Where?", "Pick", [("d_x", "X", None), ("d_y", "Y", None)]))
    assert [r[0]["callback_data"] for r in p["reply_markup"]["inline_keyboard"]] == ["d_x", "d_y"]
    m, p = telegram.to_telegram(d360.audio_body(KEY, "https://s3/a.mp3"))
    assert m == "sendAudio" and p["audio"] == "https://s3/a.mp3"


def test_inbound_text_tap_location_and_start():
    assert telegram.inbound({"message": {"message_id": 7, "chat": {"id": 12345}, "text": "/start"}})["text"] == "नमस्ते"
    tap = telegram.inbound({"callback_query": {"id": "q1", "data": "lang_hi",
                                               "message": {"chat": {"id": 12345}}}})
    assert tap["from"] == KEY and tap["choice"] == "lang_hi" and tap["callback_id"] == "q1"
    loc = telegram.inbound({"message": {"message_id": 8, "chat": {"id": 12345},
                                        "location": {"latitude": 29.9, "longitude": 73.9}}})
    assert loc["type"] == "location" and loc["location"][:2] == (29.9, 73.9)


class Table:
    def __init__(self):
        self.items = {}

    def get_item(self, Key):
        k = Key.get("phone")
        return {"Item": dict(self.items[k])} if k in self.items else {}

    def put_item(self, Item):
        self.items[Item.get("phone") or Item.get("alert_id")] = Item


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setenv("_PAALA_SECRETS_LOADED", "1")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "s3cret")
    monkeypatch.delenv("AUDIO_BUCKET", raising=False)
    monkeypatch.delenv("D360_API_KEY", raising=False)
    subs, alerts = Table(), Table()
    monkeypatch.setattr(tw, "_tables", lambda: (subs, alerts))
    sent = []
    monkeypatch.setattr(telegram, "send", lambda body, post=None: sent.append(body) or "1")
    monkeypatch.setattr(telegram, "call", lambda method, payload, token=None, timeout=15: {"ok": True})
    monkeypatch.setattr(tw, "live_check", lambda f: ("none", 9.0, "tomorrow morning around 7 am"))
    return subs, alerts, sent


def hit(update, secret="s3cret"):
    return tw.handler({"headers": {"X-Telegram-Bot-Api-Secret-Token": secret},
                       "body": json.dumps(update)})


def test_wrong_secret_is_refused(bot):
    assert hit({"message": {"message_id": 1, "chat": {"id": 1}, "text": "hi"}}, secret="x")["statusCode"] == 403


def test_full_setup_on_telegram_then_demo(bot):
    subs, alerts, sent = bot
    upd = lambda i, **m: {"message": {"message_id": i, "chat": {"id": 12345}, **m}}
    tap = lambda i, data: {"callback_query": {"id": f"q{i}", "data": data, "message": {"chat": {"id": 12345}}}}
    hit(upd(1, text="/start"))
    for i, data in enumerate(["lang_en", "d_ganganagar", "c_mustard", "s_flowering", "t_17"], 2):
        hit(tap(i, data))
    f = subs.items[KEY]
    assert f["step"] == "done" and f["channels"] == "telegram" and f["lang"] == "en"
    assert any("/demo" in b.get("text", {}).get("body", "") for b in sent)   # hint after setup
    sent.clear()
    hit(upd(9, text="/demo"))
    alert = sent[0]
    assert alert["type"] == "interactive" and "thiourea" in alert["interactive"]["body"]["text"].lower()
    assert any(a.get("kind") == "demo" and a.get("level") == "alert" for a in alerts.items.values())


def test_demo_before_setup_uses_ganganagar_defaults(bot):
    subs, alerts, sent = bot
    hit({"message": {"message_id": 3, "chat": {"id": 777}, "text": "/demo"}})
    assert sent and sent[0]["type"] == "interactive"


def test_demo_for_hardy_stage_explains_then_shows_flowering(bot):
    subs, alerts, sent = bot
    subs.items[KEY] = {"phone": KEY, "step": "done", "lang": "en", "lat": "29.92", "lon": "73.88",
                       "crop": "mustard", "stage": "vegetative", "place": "x"}
    hit({"message": {"message_id": 4, "chat": {"id": 12345}, "text": "/demo"}})
    assert "stayed quiet" in sent[0]["text"]["body"] and sent[1]["type"] == "interactive"


def test_button_reply_is_saved(bot):
    subs, alerts, sent = bot
    subs.items[KEY] = {"phone": KEY, "step": "done", "lang": "hi", "lat": "1", "lon": "2",
                       "crop": "mustard", "stage": "flowering"}
    hit({"callback_query": {"id": "q9", "data": "done", "message": {"chat": {"id": 12345}}}})
    assert any(a.get("reply") == "done" and a.get("provider") == "telegram" for a in alerts.items.values())


def test_demo_tap_is_kept_apart_and_creates_no_record(bot):
    subs, alerts, sent = bot
    hit({"message": {"message_id": 5, "chat": {"id": 999}, "text": "/demo"}})
    ids = [b["reply"]["id"] for b in sent[0]["interactive"]["action"]["buttons"]] \
        if sent[0]["interactive"]["type"] == "button" else []
    assert ids == ["demo_done", "demo_not_done"]
    sent.clear()
    hit({"callback_query": {"id": "q5", "data": "demo_done", "message": {"chat": {"id": 999}}}})
    replies = [a for a in alerts.items.values() if a.get("provider") == "telegram"]
    assert replies and all(a["kind"] == "demo_reply" for a in replies)
    assert "tg:999" not in subs.items                     # no farmer record from a demo tap
    assert "demo" in sent[0]["text"]["body"].lower() or "डेमो" in sent[0]["text"]["body"]


def test_live_alert_tap_is_a_real_reply(bot):
    subs, alerts, sent = bot
    subs.items[KEY] = {"phone": KEY, "step": "done", "lang": "en", "lat": "1", "lon": "2",
                       "crop": "mustard", "stage": "flowering"}
    hit({"callback_query": {"id": "q6", "data": "done", "message": {"chat": {"id": 12345}}}})
    assert any(a.get("kind") == "reply" and a.get("reply") == "done" for a in alerts.items.values())
