import importlib
import urllib.parse

import pytest

from services.messenger import (
    MessengerError, Recipient, Reply, TwilioConfig, build_params, is_valid_signature,
    parse_reply, send_message, twilio_signature, twiml, whatsapp_address,
)

CFG = TwilioConfig("ACtest", "secret-token", "whatsapp:+17372508034")


def test_whatsapp_address_adds_prefix_once():
    assert whatsapp_address("+919812345678") == "whatsapp:+919812345678"
    assert whatsapp_address("whatsapp:+919812345678") == "whatsapp:+919812345678"
    with pytest.raises(ValueError):
        whatsapp_address("9812345678")


def test_template_and_free_text_are_exclusive():
    p = build_params("+919812345678", CFG.from_number, content_sid="HX1",
                     content_variables={"1": "Ganganagar"})
    assert p["ContentSid"] == "HX1" and p["ContentVariables"] == '{"1": "Ganganagar"}'
    with pytest.raises(ValueError):
        build_params("+919812345678", CFG.from_number, content_sid="HX1", body="hi")
    with pytest.raises(ValueError):
        build_params("+919812345678", CFG.from_number)


def test_demo_recipient_never_calls_twilio():
    def boom(*_):
        raise AssertionError("demo must not reach the network")
    r = send_message(Recipient("+919812345678", is_demo=True), body="Frost tonight",
                     config=CFG, post=boom)
    assert r.channel == "demo" and r.message_sid is None


def test_real_recipient_posts_to_twilio():
    sent = {}
    def fake(cfg, params):
        sent.update(params)
        return {"sid": "SM123", "status": "queued"}
    r = send_message(Recipient("+919812345678", is_demo=False), body="Frost tonight",
                     media_url="https://example.com/a.mp3", config=CFG, post=fake)
    assert r.message_sid == "SM123" and r.channel == "whatsapp"
    assert sent["From"] == "whatsapp:+17372508034" and sent["MediaUrl"].endswith(".mp3")


def test_missing_config_is_an_error():
    with pytest.raises(MessengerError):
        TwilioConfig.from_env({})


@pytest.mark.parametrize("text,expected", [
    ("Done", Reply.DONE), ("ho gaya", Reply.DONE), ("हो गया", Reply.DONE), ("1", Reply.DONE),
    ("not done", Reply.NOT_DONE), ("NOT DONE", Reply.NOT_DONE), ("nahi", Reply.NOT_DONE),
    ("नहीं हुआ", Reply.NOT_DONE), ("hello", Reply.UNKNOWN), ("", Reply.UNKNOWN),
])
def test_parse_reply(text, expected):
    assert parse_reply(text) is expected


def test_signature_round_trip_and_tamper():
    url = "https://abc.ngrok.app/webhook/whatsapp"
    params = {"From": "whatsapp:+919812345678", "Body": "done", "MessageSid": "SM1"}
    sig = twilio_signature("secret-token", url, params)
    assert is_valid_signature("secret-token", url, params, sig)
    assert not is_valid_signature("secret-token", url, {**params, "Body": "not done"}, sig)
    assert not is_valid_signature("other-token", url, params, sig)
    assert not is_valid_signature("secret-token", url, params, None)


def test_twiml_escapes_text():
    assert twiml() .endswith("<Response></Response>")
    assert "<Message>a &lt; b</Message>" in twiml("a < b")


def _event(params, sig, host="abc.ngrok.app", path="/webhook/whatsapp"):
    return {"headers": {"Host": host, "X-Twilio-Signature": sig}, "rawPath": path,
            "requestContext": {"stage": "$default"}, "body": urllib.parse.urlencode(params)}


def test_webhook_accepts_signed_reply_and_rejects_unsigned(monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret-token")
    monkeypatch.delenv("TWILIO_WEBHOOK_URL", raising=False)
    webhook = importlib.import_module("handlers.whatsapp_webhook")
    params = {"From": "whatsapp:+919812345678", "Body": "Done", "MessageSid": "SM1"}
    sig = twilio_signature("secret-token", "https://abc.ngrok.app/webhook/whatsapp", params)

    ok = webhook.handler(_event(params, sig))
    assert ok["statusCode"] == 200 and "saved: done" in ok["body"]
    assert ok["headers"]["Content-Type"] == "text/xml"
    assert webhook.handler(_event(params, "bad"))["statusCode"] == 403
