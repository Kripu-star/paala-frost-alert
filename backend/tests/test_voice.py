import urllib.parse

import pytest

from handlers import nightly, voice_webhook
from services.messenger import (
    Recipient, Reply, TwilioConfig, parse_digit, place_call, twilio_signature,
    voice_route_url, voice_twiml,
)

CFG = TwilioConfig("ACtest", "secret-token", "whatsapp:+17372508034")
BASE = "https://abc.execute-api.ap-south-1.amazonaws.com"
DIGEST = "0123456789abcdef0123"


def test_place_call_sends_only_trial_safe_params(monkeypatch):
    monkeypatch.delenv("TWILIO_VOICE_FROM", raising=False)
    seen = {}

    def post(cfg, params, resource):
        seen.update(params, resource=resource)
        return {"sid": "CA1", "status": "queued"}
    r = place_call(Recipient("+919812345678", is_demo=False), f"{BASE}/voice/alert?id=x",
                   config=CFG, post=post)
    assert seen == {"To": "+919812345678", "From": "+17372508034",
                    "Url": f"{BASE}/voice/alert?id=x", "resource": "Calls"}
    assert r.channel == "voice" and r.message_sid == "CA1"


def test_demo_recipient_is_never_called():
    def post(*a, **k):
        raise AssertionError("demo must not reach Twilio")
    assert place_call(Recipient("+919812345678", True), "u", post=post).channel == "demo"


def test_voice_twiml_plays_then_gathers_one_key():
    xml = voice_twiml("https://s3/a.mp3?X=1&Y=2", f"{BASE}/voice/reply?id=a&lang=hi")
    assert "<Play>https://s3/a.mp3?X=1&amp;Y=2</Play>" in xml
    assert 'numDigits="1"' in xml and "id=a&amp;lang=hi" in xml


@pytest.mark.parametrize("digits,reply", [("1", Reply.DONE), ("2", Reply.NOT_DONE),
                                          ("9", Reply.UNKNOWN), (None, Reply.UNKNOWN)])
def test_parse_digit(digits, reply):
    assert parse_digit(digits) is reply


def _event(path, params, token="secret-token", signature=None):
    query = urllib.parse.urlencode({"id": "live-x", "lang": "hi", "a": DIGEST})
    url = f"{BASE}{path}?{query}"
    sig = signature or twilio_signature(token, url, params)
    return {"rawPath": path, "rawQueryString": query,
            "queryStringParameters": {"id": "live-x", "lang": "hi", "a": DIGEST},
            "headers": {"X-Twilio-Signature": sig},
            "body": urllib.parse.urlencode(params)}


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret-token")
    monkeypatch.setenv("PUBLIC_API_URL", BASE)
    monkeypatch.delenv("TWILIO_SECRET_ARN", raising=False)
    monkeypatch.delenv("ALERTS_TABLE", raising=False)


def test_alert_route_plays_our_voice_note(env, monkeypatch):
    import services.voice as voice
    monkeypatch.setattr(voice, "presigned_url", lambda key: f"https://s3/{key}")
    res = voice_webhook.handler(_event("/voice/alert", {"CallSid": "CA1"}))
    assert res["statusCode"] == 200
    assert f"<Play>https://s3/audio/hi/{DIGEST}.mp3</Play>" in res["body"]
    assert "/voice/reply?id=live-x" in res["body"]


def test_bad_signature_is_refused(env):
    res = voice_webhook.handler(_event("/voice/alert", {"CallSid": "CA1"}, signature="nope"))
    assert res["statusCode"] == 403


def test_reply_route_thanks_or_asks_again(env):
    done = voice_webhook.handler(_event("/voice/reply", {"CallSid": "CA1", "Digits": "1"}))
    assert "धन्यवाद" in done["body"] and "<Hangup/>" in done["body"]
    again = voice_webhook.handler(_event("/voice/reply", {"CallSid": "CA1", "Digits": "7"}))
    assert "<Gather" in again["body"] and "1 दबाएं" in again["body"]


def test_nightly_calls_with_a_signed_route(monkeypatch, config):
    monkeypatch.setenv("PUBLIC_API_URL", BASE)
    monkeypatch.setenv("AUDIO_BUCKET", "bucket")
    monkeypatch.setenv("ALERT_CHANNELS", "voice")
    import services.voice as voice
    spoken = []
    monkeypatch.setattr(voice, "voice_note_url", lambda text, lang: spoken.append(text) or "u")
    calls = []
    monkeypatch.setattr(nightly, "place_call",
                        lambda r, url: calls.append(url) or
                        type("R", (), {"message_sid": "CA9", "status": "queued"})())
    monkeypatch.setattr(nightly, "send_message",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("voice only")))
    sub = {"phone": "+919800000001", "lat": "29.92", "lon": "73.92", "crop": "mustard",
           "stage": "flowering", "lang": "hi"}
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 20, 17, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    rec = nightly.check_subscriber(sub, config, "ganganagar-2026-01-13", now)
    assert rec["call_result"] == {"sid": "CA9", "status": "queued"}
    assert "text_result" not in rec
    assert spoken[0].endswith("2 दबाएं।") and spoken[0].startswith("डेमो")
    (url,) = calls
    assert url.startswith(f"{BASE}/voice/alert?id=replay-") and "lang=hi" in url


def test_channels_for():
    assert nightly.channels_for({}) == {"whatsapp", "voice"}
    assert nightly.channels_for({"channels": "voice"}) == {"voice"}
    assert nightly.channels_for({"channels": ["WhatsApp"]}) == {"whatsapp"}


def test_unsigned_trial_webhook_needs_url_token_and_our_account(monkeypatch):
    from handlers import voice_webhook as vw
    monkeypatch.setenv("_PAALA_SECRETS_LOADED", "1")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC_ours")
    monkeypatch.setenv("VOICE_WEBHOOK_TOKEN", "secret-t")
    calls = []
    monkeypatch.setattr(vw.signup, "incoming", lambda caller, invoke=None, called="": calls.append(caller) or "<Response/>")
    def ev(t, account):
        return {"rawPath": "/voice/incoming", "headers": {"host": "x"},
                "queryStringParameters": {"t": t} if t else None,
                "body": f"AccountSid={account}&From=%2B919800000001&To=%2B17372212163"}
    assert vw.handler(ev(None, "AC_ours"))["statusCode"] == 403        # no signature, no token
    assert vw.handler(ev("wrong", "AC_ours"))["statusCode"] == 403     # bad token
    assert vw.handler(ev("secret-t", "AC_other"))["statusCode"] == 403  # someone else's account
    assert vw.handler(ev("secret-t", "AC_ours"))["statusCode"] == 200 and calls == ["+919800000001"]


def test_every_voice_url_carries_the_token(monkeypatch):
    from handlers import signup_flow
    from services.messenger import voice_route_url
    monkeypatch.setenv("VOICE_WEBHOOK_TOKEN", "secret-t")
    assert "t=secret-t" in voice_route_url("https://x", "/voice/alert", "a1", "hi", "d" * 20)
    assert "t=secret-t" in signup_flow._url("https://x", step="start")
    monkeypatch.delenv("VOICE_WEBHOOK_TOKEN")
    assert "t=" not in signup_flow._url("https://x", step="start")
