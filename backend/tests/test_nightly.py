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
    for k in ("TWILIO_AUTH_TOKEN", "TWILIO_ACCOUNT_SID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("TWILIO_SECRET_ARN", "arn:test")
    load_twilio_env(Fake())
    load_twilio_env(Fake())
    import os
    assert os.environ["TWILIO_AUTH_TOKEN"] == "t" and Fake.calls == 1
