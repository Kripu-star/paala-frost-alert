import json
import urllib.parse

import pytest

from handlers import signup_flow as flow
from handlers import voice_webhook
from services import signup as s
from services.messenger import twilio_signature

BASE = "https://abc.execute-api.ap-south-1.amazonaws.com"
PLACE = s.Place("335001", "Ganganagar", "Rajasthan", 29.92, 73.87)


# --- Paala ID ----------------------------------------------------------------

def test_farmer_id_is_six_digits_and_skips_easy_ones():
    # 111111 (all one digit), 123456 and 654321 (runs) are skipped.
    picks = iter([111111, 123456, 654321, 482715])
    assert s.new_farmer_id(rand=lambda n: next(picks) - 100000) == "482715"


def test_farmer_id_retries_when_taken():
    vals = iter([482715 - 100000, 590314 - 100000])
    assert s.new_farmer_id(lambda f: f == "482715", rand=lambda n: next(vals)) == "590314"


def test_spoken_digits():
    assert s.spoken_digits("482715") == "चार, आठ, दो, सात, एक, पाँच"


# --- PIN lookup ----------------------------------------------------------------

def fake_get_json(url):
    if "postalpincode" in url:
        if url.endswith("/335001"):
            return [{"Status": "Success", "PostOffice": [
                {"Name": "12z", "District": "Ganganagar", "Division": "Sriganganagar",
                 "Block": "NA", "State": "Rajasthan"}]}]
        return [{"Status": "Error", "PostOffice": None}]
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    if "nominatim" in url:
        return []  # these tests cover the Open-Meteo backup
    assert q["countryCode"] == "IN"
    if q["name"] == "Ganganagar":  # real behaviour: no Rajasthan entry under this name
        return {"results": [{"latitude": 24.6, "longitude": 92.9, "admin1": "Assam"}]}
    if q["name"] == "Sriganganagar":
        return {"results": [
            {"latitude": 1, "longitude": 2, "admin1": "Rajasthan", "admin2": "Bikaner", "population": 9},
            {"latitude": 29.92, "longitude": 73.87, "admin1": "Rajasthan", "admin2": "Ganganagar",
             "population": 1}]}
    return {}


def test_lookup_pin_never_takes_another_states_place():
    p = s.lookup_pin("335001", get_json=fake_get_json)
    assert (p.district, p.state, p.lat, p.lon) == ("Ganganagar", "Rajasthan", 29.92, 73.87)


def osm(state, lat=29.8959, lon=73.8872):
    def get_json(url):
        if "postalpincode" in url:
            return fake_get_json(url)
        if "nominatim" in url:
            return [{"lat": str(lat), "lon": str(lon),
                     "address": {"state": state, "state_district": "Sri Ganganagar"}}]
        raise AssertionError("OpenStreetMap answered; no backup search needed")
    return get_json


def test_lookup_pin_uses_openstreetmap_when_state_agrees():
    p = s.lookup_pin("335001", get_json=osm("Rajasthan"))
    assert (p.district, p.state, p.lat, p.lon) == ("Ganganagar", "Rajasthan", 29.8959, 73.8872)


def test_lookup_pin_ignores_openstreetmap_in_another_state():
    def get_json(url):
        if "nominatim" in url:
            return osm("Assam")(url)
        return fake_get_json(url)
    p = s.lookup_pin("335001", get_json=get_json)
    assert (p.state, p.lat) == ("Rajasthan", 29.92)  # from the backup search


def test_lookup_pin_works_when_india_post_is_down():
    def get_json(url):
        if "postalpincode" in url:
            raise OSError("down")
        return osm("Rajasthan")(url)
    p = s.lookup_pin("335001", get_json=get_json)
    assert (p.district, p.state) == ("Sri Ganganagar", "Rajasthan")


def test_lookup_pin_gives_up_rather_than_guess():
    def only_assam(url):
        if "postalpincode" in url:
            return fake_get_json(url)
        if "nominatim" in url:
            return []
        return {"results": [{"latitude": 24.6, "longitude": 92.9, "admin1": "Assam"}]}
    assert s.lookup_pin("335001", get_json=only_assam) is None


@pytest.mark.parametrize("pin", ["999999", "12345", "abcdef", "012345", ""])
def test_lookup_pin_unknown_or_malformed(pin):
    assert s.lookup_pin(pin, get_json=fake_get_json) is None


def test_lookup_pin_service_down():
    def boom(url):
        raise OSError("down")
    assert s.lookup_pin("335001", get_json=boom) is None


# --- menu steps ----------------------------------------------------------------

def test_start_welcomes_and_asks_stage_for_the_only_crop():
    xml = flow.step(BASE, {"step": "start"}, {})
    assert "स्वागत" in xml and "दो छोटे सवालों" in xml and "फूल आना के लिए 2 दबाएं" in xml
    assert "पौध या बढ़वार के लिए 1 दबाएं" in xml
    assert "step=stage&amp;crop=mustard" in xml


def test_stage_then_pin():
    xml = flow.step(BASE, {"step": "stage", "crop": "mustard"}, {"Digits": "2"})
    assert 'numDigits="6"' in xml and "stage=flowering" in xml and "पिन कोड" in xml


def test_bad_stage_key_asks_again():
    xml = flow.step(BASE, {"step": "stage", "crop": "mustard"}, {"Digits": "9"})
    assert "step=stage" in xml and "फूल आना" in xml


def test_pin_saves_and_reads_out_the_id():
    saved = {}

    def save(phone, crop, stage, place, twilio_number=""):
        saved.update(phone=phone, crop=crop, stage=stage, district=place.district,
                     twilio_number=twilio_number)
        return "482715"
    xml = flow.step(BASE, {"step": "pin", "crop": "mustard", "stage": "flowering"},
                    {"Digits": "335001", "To": "+919523723287", "From": "+17372212163"},
                    lookup=lambda pin: PLACE, save=save)
    assert saved == {"phone": "+919523723287", "crop": "mustard", "stage": "flowering",
                     "district": "Ganganagar", "twilio_number": "+17372212163"}
    assert "चार, आठ, दो, सात, एक, पाँच" in xml and "<Hangup/>" in xml


def test_unknown_pin_retries_once_then_gives_up():
    q = {"step": "pin", "crop": "mustard", "stage": "flowering"}
    first = flow.step(BASE, q, {"Digits": "999999"}, lookup=lambda p: None)
    assert "attempt=2" in first and "नहीं मिला" in first
    second = flow.step(BASE, {**q, "attempt": "2"}, {"Digits": "999999"}, lookup=lambda p: None)
    assert "<Hangup/>" in second and "<Gather" not in second


def test_tampered_crop_or_stage_ends_the_call():
    assert "<Hangup/>" in flow.step(BASE, {"step": "pin", "crop": "rice", "stage": "x"}, {})
    assert "<Hangup/>" in flow.step(BASE, {"step": "pin", "crop": "mustard", "stage": "x"}, {})


# --- missed call ---------------------------------------------------------------

def test_incoming_rejects_and_queues_call_back(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "paala-dev-voice")
    calls = []
    xml = flow.incoming("+919523723287", invoke=lambda **kw: calls.append(kw), called="+17372212163")
    assert '<Reject reason="busy"/>' in xml
    (kw,) = calls
    assert kw["InvocationType"] == "Event"
    assert json.loads(kw["Payload"]) == {"callback": "+919523723287", "from": "+17372212163"}


def test_incoming_still_rejects_if_queueing_fails(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "x")

    def boom(**kw):
        raise RuntimeError("no")
    assert "<Reject" in flow.incoming("+919523723287", invoke=boom)
    assert "<Reject" in flow.incoming("anonymous", invoke=boom)


def test_call_back_rings_the_signup_menu(monkeypatch):
    monkeypatch.setenv("PUBLIC_API_URL", BASE)
    seen = {}

    def call(recipient, url):
        seen.update(phone=recipient.phone, url=url)
        return type("R", (), {"message_sid": "CA5"})()
    assert flow.call_back("+919523723287", sleep=lambda s: None, call=call) == {"sid": "CA5"}
    assert seen == {"phone": "+919523723287", "url": f"{BASE}/voice/signup?step=start"}


def test_lambda_async_event_routes_to_call_back(monkeypatch):
    monkeypatch.delenv("TWILIO_SECRET_ARN", raising=False)
    got = []
    monkeypatch.setattr(flow, "call_back",
                        lambda phone, from_number="": got.append((phone, from_number)) or {"sid": "x"})
    assert voice_webhook.handler({"callback": "+919523723287", "from": "+17372212163"}) == {"sid": "x"}
    assert got == [("+919523723287", "+17372212163")]


def test_call_back_comes_from_the_number_the_farmer_called(monkeypatch):
    monkeypatch.setenv("PUBLIC_API_URL", BASE)
    seen = {}

    def call(recipient, url, from_number=None):
        seen["from"] = from_number
        return type("R", (), {"message_sid": "CA6"})()
    flow.call_back("+919523723287", sleep=lambda s: None, call=call, from_number="+17372212163")
    assert seen["from"] == "+17372212163"


def test_place_call_uses_given_caller_id(monkeypatch):
    from services.messenger import TwilioConfig, Recipient as R, place_call
    sent = {}
    cfg = TwilioConfig("AC1", "t", "whatsapp:+17372508034")
    place_call(R("+919523723287", is_demo=False), "https://x/voice/alert", config=cfg,
               post=lambda c, p, resource=None: sent.update(p) or {"sid": "CA7"},
               from_number="+17372212163")
    assert sent["From"] == "+17372212163"


def test_signup_route_checks_signature(monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setenv("PUBLIC_API_URL", BASE)
    monkeypatch.delenv("TWILIO_SECRET_ARN", raising=False)
    query = "step=start"
    params = {"CallSid": "CA1"}
    sig = twilio_signature("tok", f"{BASE}/voice/signup?{query}", params)
    ev = {"rawPath": "/voice/signup", "rawQueryString": query,
          "queryStringParameters": {"step": "start"},
          "headers": {"X-Twilio-Signature": sig}, "body": urllib.parse.urlencode(params)}
    assert voice_webhook.handler(ev)["statusCode"] == 200
    ev["headers"]["X-Twilio-Signature"] = "bad"
    assert voice_webhook.handler(ev)["statusCode"] == 403


# --- saving --------------------------------------------------------------------

class FakeTable:
    def __init__(self, items=None):
        self.items = dict(items or {})

    def get_item(self, Key):
        item = self.items.get(Key["phone"])
        return {"Item": item} if item else {}

    def put_item(self, Item):
        self.items[Item["phone"]] = Item

    def query(self, **kw):
        return {"Items": []}


def test_new_farmer_gets_an_id_and_voice_channel(monkeypatch):
    monkeypatch.setattr(s, "new_farmer_id", lambda taken: "482715")
    t = FakeTable()
    assert flow.save_subscriber("+919523723287", "mustard", "flowering", PLACE, table=t) == "482715"
    item = t.items["+919523723287"]
    assert item["farmer_id"] == "482715" and item["channels"] == "voice"
    assert item["lat"] == "29.92" and item["place"] == "Ganganagar" and item["source"] == "missed_call"


def test_returning_farmer_keeps_id_and_settings(monkeypatch):
    monkeypatch.setattr(s, "new_farmer_id", lambda taken: pytest.fail("must reuse ID"))
    t = FakeTable({"+919523723287": {"phone": "+919523723287", "farmer_id": "590314",
                                      "channels": "whatsapp,voice", "created_at": "2026-12-01T10:00"}})
    assert flow.save_subscriber("+919523723287", "mustard", "pod", PLACE, table=t) == "590314"
    item = t.items["+919523723287"]
    assert item["stage"] == "pod" and item["channels"] == "whatsapp,voice"
    assert item["created_at"] == "2026-12-01T10:00"
