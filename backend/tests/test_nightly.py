from datetime import datetime, timedelta, timezone

import pytest

from handlers import nightly
from services.messenger import MessengerError, SendResult
from services.secrets import load_twilio_env

NOW = datetime(2026, 12, 20, 17, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
SUB = {"phone": "+919800000001", "lat": "29.92", "lon": "73.92", "crop": "mustard",
       "stage": "flowering", "lang": "hi", "place": "Ganganagar"}


@pytest.fixture
def sent(monkeypatch, config):
    monkeypatch.delenv("AUDIO_BUCKET", raising=False)
    monkeypatch.delenv("BEDROCK_MODEL_ID", raising=False)
    calls = []

    def fake_send(recipient, **kw):
        calls.append((recipient, kw))
        return SendResult("whatsapp", recipient.phone, "SM1", "queued", {})
    monkeypatch.setattr(nightly, "send_message", fake_send)
    return calls


def test_replay_sends_marked_hindi_alert(sent, config):
    rec = nightly.check_subscriber(SUB, config, "ganganagar-2026-01-13", NOW)
    assert rec["level"] == "alert" and rec["kind"] == "replay"
    (recipient, kw), = sent
    assert not recipient.is_demo and kw["body"].startswith("[डेमो")
    assert "थायोयूरिया 500 ppm" in kw["body"]


def test_quiet_stage_sends_nothing(sent, config):
    rec = nightly.check_subscriber({**SUB, "stage": "vegetative"}, config,
                                   "ganganagar-2026-01-13", NOW)
    assert rec["level"] == "none" and sent == []


@pytest.mark.parametrize("error", [
    "Twilio HTTP 400 (63016: outside window)",
    "Twilio HTTP 400 (21654: ContentSid Required)",  # trial accounts
])
def test_refused_free_text_falls_back_to_template(monkeypatch, config, error):
    monkeypatch.setenv("TWILIO_ALERT_CONTENT_SID", "HX123")
    monkeypatch.setenv("AUDIO_BUCKET", "bucket")
    calls = []

    def fake_send(recipient, **kw):
        calls.append(kw)
        if kw.get("body") or kw.get("media_url"):
            raise MessengerError(error)
        return SendResult("whatsapp", recipient.phone, "SM2", "queued", {})
    monkeypatch.setattr(nightly, "send_message", fake_send)
    rec = nightly.check_subscriber(SUB, config, "ganganagar-2026-01-13", NOW)
    assert rec["text_result"]["template"] is True
    last = calls[-1]
    assert last["content_sid"] == "HX123"
    var = last["content_variables"]["1"]
    assert "थायोयूरिया 500 ppm" in var and "\n" not in var and "\t" not in var
    assert len(var) <= nightly.TEMPLATE_VAR_MAX
    # No voice note attempt once only templates are allowed.
    assert len(calls) == 2 and "skipped" in rec["voice_result"]


def test_template_variable_flattens_and_caps():
    assert nightly.template_variable("a\n\n  b\tc \n d") == "a | b c | d"
    long = nightly.template_variable("x" * 2000)
    assert len(long) == nightly.TEMPLATE_VAR_MAX and long.endswith("…")


def test_secret_loaded_only_when_needed(monkeypatch):
    class Fake:
        calls = 0

        def get_secret_value(self, SecretId):
            Fake.calls += 1
            return {"SecretString": '{"TWILIO_AUTH_TOKEN": "t", "TWILIO_ACCOUNT_SID": "AC1"}'}
    for k in ("TWILIO_AUTH_TOKEN", "TWILIO_ACCOUNT_SID", "_PAALA_SECRETS_LOADED"):
        monkeypatch.setenv(k, "x")
        monkeypatch.delenv(k)
    monkeypatch.setenv("TWILIO_SECRET_ARN", "arn:test")
    load_twilio_env(Fake())
    load_twilio_env(Fake())
    import os
    assert os.environ["TWILIO_AUTH_TOKEN"] == "t" and Fake.calls == 1


# --- 360dialog sandbox ---

def test_d360_used_when_key_set(monkeypatch, config):
    from services import d360
    monkeypatch.setenv("D360_API_KEY", "k")
    monkeypatch.delenv("AUDIO_BUCKET", raising=False)
    sent = []
    monkeypatch.setattr(d360, "send", lambda body, key=None, post=None: sent.append(body) or "wamid.1")
    rec = nightly.check_subscriber(SUB, config, "ganganagar-2026-01-13", NOW)
    assert rec["text_result"] == {"sid": "wamid.1", "status": "sent", "provider": "360dialog",
                                  "buttons": True}
    msg = sent[0]
    assert msg["to"] == "919800000001" and msg["type"] == "interactive"
    body = msg["interactive"]["body"]["text"]
    assert "थायोयूरिया" in body and len(body) <= 1024
    ids = [b["reply"]["id"] for b in msg["interactive"]["action"]["buttons"]]
    titles = [b["reply"]["title"] for b in msg["interactive"]["action"]["buttons"]]
    assert ids == ["demo_done", "demo_not_done"] and all(len(t) <= 20 for t in titles)  # a replay


def test_d360_inbound_parsing_and_token(monkeypatch):
    import json
    from handlers import d360_webhook
    from services import d360
    payload = {"entry": [{"changes": [{"field": "messages", "value": {"messages": [
        {"from": "919800000001", "id": "wamid.9", "type": "text", "text": {"body": "हो गया"}}]}}]}]}
    assert d360.inbound_texts(payload) == [("919800000001", "wamid.9", "हो गया")]
    monkeypatch.setenv("_PAALA_SECRETS_LOADED", "1")
    monkeypatch.setenv("D360_WEBHOOK_TOKEN", "secret-token")

    class T:
        def __init__(self): self.items = {}
        def get_item(self, Key): return {"Item": self.items[Key["phone"]]} if Key.get("phone") in self.items else {}
        def put_item(self, Item): self.items[Item.get("phone") or Item.get("alert_id")] = Item
    subs, alerts = T(), T()
    subs.items["+919800000001"] = {"phone": "+919800000001", "step": "done", "lang": "hi"}
    monkeypatch.setattr(d360_webhook, "_tables", lambda: (subs, alerts))
    sent = []
    monkeypatch.setattr(d360, "send", lambda body, key=None, post=None: sent.append(body))
    ev = {"body": json.dumps(payload)}
    assert d360_webhook.handler({**ev, "queryStringParameters": {"t": "wrong"}})["statusCode"] == 403
    assert d360_webhook.handler({**ev, "queryStringParameters": {"t": "secret-token"}})["statusCode"] == 200
    assert any(a.get("reply") == "done" for a in alerts.items.values()) and len(sent) == 1
    d360_webhook.handler({**ev, "queryStringParameters": {"t": "secret-token"}})  # same message again
    assert len(sent) == 1


def test_d360_state_not_saved_when_reply_fails(monkeypatch):
    import json
    from handlers import d360_webhook
    from services import d360
    monkeypatch.setenv("_PAALA_SECRETS_LOADED", "1")
    monkeypatch.setenv("D360_WEBHOOK_TOKEN", "tok")

    class T:
        def __init__(self): self.items = {}
        def get_item(self, Key): return {"Item": dict(self.items[Key["phone"]])} if Key.get("phone") in self.items else {}
        def put_item(self, Item): self.items[Item.get("phone") or Item.get("alert_id")] = Item
    subs, alerts = T(), T()
    subs.items["+919800000001"] = {"phone": "+919800000001", "step": "done", "lang": "hi",
                                   "crop": "mustard", "stage": "flowering", "lat": "1", "lon": "2"}
    monkeypatch.setattr(d360_webhook, "_tables", lambda: (subs, alerts))

    def limit(body, key=None, post=None):
        raise d360.D360Error("360dialog HTTP 429 (Message limit reached)")
    monkeypatch.setattr(d360, "send", limit)
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "919800000001", "id": "w2", "type": "interactive",
         "interactive": {"type": "list_reply", "list_reply": {"id": "m_location", "title": "x"}}}]}}]}]}
    d360_webhook.handler({"body": json.dumps(payload), "queryStringParameters": {"t": "tok"}})
    assert subs.items["+919800000001"]["step"] == "done"  # unchanged: the farmer never saw the question


def test_d360_button_tap_is_read(monkeypatch):
    from services import d360
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "919800000001", "id": "wamid.b", "type": "interactive",
         "interactive": {"type": "button_reply", "button_reply": {"id": "not_done", "title": "❌ नहीं हो पाया"}}}]}}]}]}
    assert d360.inbound_replies(payload) == [("919800000001", "wamid.b", "❌ नहीं हो पाया", "not_done")]


def test_d360_falls_back_to_text_if_buttons_refused(monkeypatch, config):
    from services import d360
    monkeypatch.setenv("D360_API_KEY", "k")
    monkeypatch.delenv("AUDIO_BUCKET", raising=False)
    sent = []

    def fake(body, key=None, post=None):
        sent.append(body["type"])
        if body["type"] == "interactive":
            raise d360.D360Error("360dialog HTTP 400 (unsupported)")
        return "wamid.2"
    monkeypatch.setattr(d360, "send", fake)
    rec = nightly.check_subscriber(SUB, config, "ganganagar-2026-01-13", NOW)
    assert sent == ["interactive", "text"] and rec["text_result"]["buttons"] is False


def test_punjabi_alert_is_translated_with_hindi_voice(monkeypatch, config):
    monkeypatch.setattr(nightly, "translate", lambda text, lang: f"[{lang}] {text}")
    from services.frost_rule import assess
    import json as _j
    from datetime import date
    from services.forecast import night_window, parse_hourly
    raw = _j.loads((nightly._data_dir() / "scenarios" / "ganganagar-2026-01-13.json").read_text())
    n = night_window(parse_hourly(raw, "_previous_day1"), date(2026, 1, 13), 18, 8)
    a = assess(n, config.crop("mustard"), "flowering", config.rule)
    text, buttons, voice = nightly._render(a, config.crop("mustard"), "pa", True, None)
    assert text.startswith("(ਮਸ਼ੀਨ ਅਨੁਵਾਦ") and "[pa]" in text and voice.lang == "hi"
    assert [b[0] for b in buttons] == ["done", "not_done"]  # a live alert: real reply ids


def test_translation_failure_falls_back_to_hindi(monkeypatch, config, sent):
    def boom(text, lang):
        raise RuntimeError("translate down")
    monkeypatch.setattr(nightly, "translate", boom)
    rec = nightly.check_subscriber({**SUB, "lang": "bn"}, config, "ganganagar-2026-01-13", NOW)
    assert rec["message"].startswith("[डेमो")
