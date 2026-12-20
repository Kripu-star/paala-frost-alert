import io
import json

import pytest

from handlers import demo_api
from services.crops import RuleParams
from services.frost_rule import assess
from services.messages import build_message, speech_text, whatsapp_text
from services.messenger import Reply, parse_reply
from services.voice import audio_key, voice_note_url
from services.writer import maybe_reword

RULE = RuleParams(air_margin_c=5.5, max_cloud_cover_pct=50, max_wind_speed_kmh=10,
                  night_start_hour=18, night_end_hour=8)


@pytest.fixture
def alert(mustard, night):
    return assess(night(1.6, cloud=20, wind=3), mustard, "flowering", RULE)


# --- templates ---

def test_no_message_unless_alert(mustard, night):
    quiet = assess(night(9.0), mustard, "flowering", RULE)
    assert build_message(quiet, mustard, "hi") is None


@pytest.mark.parametrize("lang", ["hi", "en"])
def test_doses_and_safety_are_copied_word_for_word(alert, mustard, lang):
    m = build_message(alert, mustard, lang)
    spray = next(a for a in mustard.actions if a.id == "mustard_spray")
    sent = next(a for a in m.actions if a.id == "mustard_spray")
    assert sent.text == spray.text[lang] and sent.safety == spray.safety[lang]
    text = whatsapp_text(m)
    assert spray.text[lang] in text and spray.safety[lang] in text


def test_every_enabled_action_has_hindi_and_english(mustard):
    for a in mustard.enabled_actions():
        assert a.text.get("hi") and a.text.get("en"), a.id
        if a.safety:
            assert a.safety.get("hi") and a.safety.get("en"), a.id


def test_hindi_lead_names_crop_stage_temp_and_time(alert, mustard):
    m = build_message(alert, mustard, "hi")
    assert "सरसों" in m.text and "फूल आना" in m.text
    assert "1.6 °C" in m.text and "कल सुबह 7 बजे" in m.text


def test_coldest_hour_is_said_as_tomorrow_morning_or_tonight():
    from datetime import datetime
    from services.messages import when_phrase
    assert when_phrase(datetime(2026, 1, 14, 7), "en") == "tomorrow morning around 7 am"
    assert when_phrase(datetime(2026, 1, 14, 0), "en") == "around midnight"
    assert when_phrase(datetime(2026, 1, 14, 3), "hi") == "आज देर रात 3 बजे के आसपास"
    assert when_phrase(datetime(2026, 1, 13, 23), "hi") == "आज रात 11 बजे के आसपास"


def test_irrigation_comes_first(alert, mustard):
    assert build_message(alert, mustard, "en").actions[0].id == "evening_light_irrigation"


def test_speech_spells_out_units(alert, mustard):
    hi = speech_text(build_message(alert, mustard, "hi"))
    assert "डिग्री सेल्सियस" in hi and "°C" not in hi and "%" not in hi
    en = speech_text(build_message(alert, mustard, "en"))
    assert "degrees Celsius" in en and "percent" in en
    assert "कल सुबह 7 बजे" in hi and "tomorrow morning around 7 am" in en


@pytest.mark.parametrize("lang,answer", [("hi", "हो गया"), ("hi", "नहीं"), ("en", "DONE"), ("en", "NOT DONE")])
def test_reply_prompt_words_are_understood(lang, answer):
    assert parse_reply(answer) in (Reply.DONE, Reply.NOT_DONE)


def test_unsupported_language_raises(alert, mustard):
    with pytest.raises(ValueError):
        build_message(alert, mustard, "xx")


# --- optional Bedrock rewording ---

class FakeBedrock:
    def __init__(self, text=None, error=None):
        self.text, self.error, self.calls = text, error, []

    def converse(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        return {"output": {"message": {"content": [{"text": self.text}]}}}


def test_bedrock_off_by_default(alert, mustard, monkeypatch):
    monkeypatch.delenv("BEDROCK_MODEL_ID", raising=False)
    m = build_message(alert, mustard, "en")
    assert maybe_reword(m, alert.min_temp_c, client=FakeBedrock("x")) is m


def test_bedrock_rewords_only_the_lead(alert, mustard):
    m = build_message(alert, mustard, "en")
    fake = FakeBedrock("Frost is likely tonight: about 1.6 °C near 07:00. Please act this evening.")
    out = maybe_reword(m, alert.min_temp_c, client=fake, model_id="test-model")
    assert out.generated_by == "bedrock" and out.actions == m.actions
    sent = fake.calls[0]["messages"][0]["content"][0]["text"]
    assert "sulphuric" not in sent.lower() and "thiourea" not in sent.lower()


@pytest.mark.parametrize("fake", [FakeBedrock(error=RuntimeError("Operation not allowed")),
                                  FakeBedrock("Frost tonight, act now."),      # dropped the number
                                  FakeBedrock("1.6 " + "x" * 400)])           # too long
def test_bedrock_problems_fall_back_to_template(alert, mustard, fake):
    m = build_message(alert, mustard, "en")
    assert maybe_reword(m, alert.min_temp_c, client=fake, model_id="test-model") is m


# --- voice notes ---

class FakeS3:
    class exceptions:
        class ClientError(Exception):
            pass

    def __init__(self, existing=()):
        self.objects = dict.fromkeys(existing, b"")

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise self.exceptions.ClientError()

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://s3.test/{Params['Key']}"


class FakePolly:
    def __init__(self):
        self.calls = []

    def synthesize_speech(self, **kw):
        self.calls.append(kw)
        return {"AudioStream": io.BytesIO(b"mp3")}


def test_voice_note_synthesised_once_then_reused():
    s3, polly = FakeS3(), FakePolly()
    url = voice_note_url("नमस्ते", "hi", bucket="b", polly=polly, s3=s3)
    voice_note_url("नमस्ते", "hi", bucket="b", polly=polly, s3=s3)
    assert len(polly.calls) == 1 and url.endswith(audio_key("नमस्ते", "hi"))
    assert polly.calls[0]["VoiceId"] == "Kajal" and polly.calls[0]["LanguageCode"] == "hi-IN"
    assert polly.calls[0]["Engine"] == "neural"


# --- demo API (no AWS: no table, no bucket) ---

@pytest.fixture
def api(monkeypatch):
    for k in ("ALERTS_TABLE", "AUDIO_BUCKET", "BEDROCK_MODEL_ID"):
        monkeypatch.delenv(k, raising=False)
    return demo_api


def _call(api, method, path, body=None, query=None):
    resp = api.handler({"rawPath": path, "requestContext": {"http": {"method": method}},
                        "body": json.dumps(body) if body is not None else None,
                        "queryStringParameters": query})
    return resp["statusCode"], json.loads(resp["body"])


def test_replay_matches_the_contract(api):
    status, body = _call(api, "POST", "/demo/replay",
                         {"scenario": "ganganagar-2026-01-13", "stage": "flowering", "lang": "hi"})
    assert status == 200
    assert body["assessment"]["level"] == "alert" and body["observed"]["min_temp_c"] == -0.6
    assert body["message"]["lang"] == "hi" and body["message"]["generated_by"] == "config"
    assert body["delivery"] == {"channel": "demo", "status": "demo"}
    assert len(body["hourly"]) == 15 and body["alert_id"].startswith("demo-")
    assert set(body["rule"]) == {"max_cloud_cover_pct", "max_wind_speed_kmh", "air_margin_c"}


def test_replay_quiet_stage_has_no_message(api):
    status, body = _call(api, "POST", "/demo/replay", {"stage": "vegetative"})
    assert status == 200 and body["message"] is None and body["why"]


@pytest.mark.parametrize("body", [{"stage": "nope"}, {"lang": "fr"}, {"scenario": "x"}])
def test_replay_rejects_bad_input(api, body):
    status, out = _call(api, "POST", "/demo/replay", body)
    assert status == 400 and out["error"] == "bad_request"


def test_reply_validates(api):
    assert _call(api, "POST", "/demo/reply", {"alert_id": "demo-abc", "reply": "done"})[0] == 200
    assert _call(api, "POST", "/demo/reply", {"alert_id": "demo-abc", "reply": "maybe"})[0] == 400
    assert _call(api, "POST", "/demo/reply", {"reply": "done"})[0] == 400


def test_live_uses_forecast(api, monkeypatch, load_fixture):
    raw = load_fixture("ganganagar_2026-01-13_previous_day1.json")
    live = {"latitude": raw["latitude"], "longitude": raw["longitude"],
            "hourly": {k.replace("_previous_day1", ""): v for k, v in raw["hourly"].items()}}
    monkeypatch.setattr(api, "fetch_live", lambda lat, lon, forecast_days=2: live)
    monkeypatch.setattr(api, "datetime", type("D", (), {"now": staticmethod(
        lambda tz=None: __import__("datetime").datetime(2026, 1, 13, 17, 0, tzinfo=tz))}))
    status, body = _call(api, "GET", "/demo/live", query={"lat": "29.92", "lon": "73.92"})
    assert status == 200 and body["night_of"] == "2026-01-13" and body["observed"] is None
    assert body["assessment"]["level"] == "alert"


def test_live_rejects_points_outside_india(api):
    assert _call(api, "GET", "/demo/live", query={"lat": "51.5", "lon": "0.1"})[0] == 400


def test_base64_body_is_decoded(api):
    import base64
    resp = api.handler({"rawPath": "/demo/replay", "requestContext": {"http": {"method": "POST"}},
                        "isBase64Encoded": True,
                        "body": base64.b64encode(b'{"stage": "zzz"}').decode()})
    assert resp["statusCode"] == 400 and "zzz" in resp["body"]


def test_unknown_route_is_404(api):
    assert _call(api, "GET", "/nope")[0] == 404
