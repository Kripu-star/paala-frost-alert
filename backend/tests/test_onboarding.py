import pytest

from services import d360, onboarding

PHONE = "+919800000001"


def msg(text="", choice=None, location=None, type_="text"):
    return {"from": PHONE, "id": "w1", "type": type_, "text": text, "choice": choice, "location": location}


def ok_check(f):
    return ("none", 9.5, "कल सुबह 7 बजे के आसपास")


def step(config, farmer, m, check=ok_check):
    return onboarding.handle(farmer, m, config, check, "2026-12-20T15:00")


def test_full_setup_by_taps(config):
    f, out, _ = step(config, None, msg("नमस्ते"))
    assert f["step"] == "lang" and out[0]["type"] == "interactive" and f["active"] is False
    f, out, _ = step(config, f, msg(choice="lang_hi"))
    assert f["lang"] == "hi" and f["step"] == "location"
    assert out[0]["interactive"]["type"] == "list"
    assert len(out[0]["interactive"]["action"]["sections"][0]["rows"]) <= 10
    f, out, _ = step(config, f, msg(choice="d_ganganagar"))
    assert f["place"] == "श्रीगंगानगर" and f["step"] == "crop"
    f, out, _ = step(config, f, msg(choice="c_mustard"))
    assert f["crop"] == "mustard" and f["step"] == "stage"
    titles = [b["reply"]["title"] for b in out[0]["interactive"]["action"]["buttons"]]
    assert all(len(t) <= 20 for t in titles) and len(titles) == 3
    f, out, _ = step(config, f, msg(choice="s_flowering"))
    assert f["step"] == "done" and f["active"] is True and f["stage"] == "flowering"
    body = out[0]["text"]["body"]
    assert "खतरा नहीं" in body and "9.5 °C" in body


def test_shared_location_is_used(config):
    f = {"phone": PHONE, "step": "location", "lang": "en"}
    f, out, _ = step(config, f, msg(type_="location", location=(29.9, 73.9, "My field")))
    assert (f["lat"], f["lon"], f["place"]) == ("29.9", "73.9", "My field") and f["step"] == "crop"


def test_unsupported_crop_offers_mustard(config):
    f = {"phone": PHONE, "step": "crop", "lang": "hi", "place": "x"}
    f, out, _ = step(config, f, msg(choice="c_wheat"))
    assert f["step"] == "crop" and "जल्द" in out[0]["interactive"]["body"]["text"]


def test_gibberish_during_setup_repeats_question(config):
    f = {"phone": PHONE, "step": "lang"}
    f2, out, _ = step(config, f, msg("asdf"))
    assert f2["step"] == "lang" and out[0]["type"] == "interactive"


def test_alert_reply_buttons_and_text(config):
    f = {"phone": PHONE, "step": "done", "lang": "hi", "active": True}
    _, out, ev = step(config, f, msg(choice="not_done", type_="interactive"))
    assert ev["reply"] == "not_done" and ev["via"] == "button" and "KVK" in out[0]["text"]["body"]
    _, out, ev = step(config, f, msg("haan"))
    assert ev["reply"] == "done" and ev["via"] == "text"


@pytest.mark.parametrize("word,field,value", [("बंद", "active", False), ("resume", "active", True),
                                              ("बदलें", "step", "crop")])
def test_commands(config, word, field, value):
    f = {"phone": PHONE, "step": "done", "lang": "hi", "active": True, "place": "x"}
    f2, out, _ = step(config, f, msg(word))
    assert f2[field] == value and len(out) == 1


def test_setup_finishes_without_forecast(config):
    f = {"phone": PHONE, "step": "stage", "lang": "en", "crop": "mustard", "place": "x"}
    f, out, _ = step(config, f, msg(choice="s_pod"), check=lambda f: None)
    assert f["step"] == "done" and "Couldn't get tonight" in out[0]["text"]["body"]


def test_old_records_count_as_set_up(config):
    f = {"phone": PHONE, "lang": "hi"}  # made before the conversation existed
    _, out, ev = step(config, f, msg("done"))
    assert ev["reply"] == "done"


def test_key_per_phone(monkeypatch):
    monkeypatch.setenv("D360_API_KEY", "default")
    monkeypatch.setenv("D360_KEYS", '{"+919800000002": "friend"}')
    assert d360.key_for("919800000002") == "friend" and d360.key_for(PHONE) == "default"
