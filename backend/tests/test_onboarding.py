import pytest

from services import d360, onboarding
from services.translate import TranslationRejected, numbers, translate

PHONE = "+919800000001"


def msg(text="", choice=None, location=None, type_="text"):
    return {"from": PHONE, "id": "w1", "type": type_, "text": text, "choice": choice, "location": location}


def ok_check(f):
    return ("none", 9.5, "कल सुबह 7 बजे के आसपास")


def fake_tr(text, lang):
    return f"[{lang}] {text}"


def step(config, farmer, m, check=ok_check, tr=fake_tr):
    return onboarding.handle(farmer, m, config, check, "2026-12-20T15:00", translator=tr)


def body_of(out):
    o = out[0]
    return o["text"]["body"] if o["type"] == "text" else o["interactive"]["body"]["text"]


def test_full_setup_by_taps(config):
    f, out, _ = step(config, None, msg("नमस्ते"))
    assert f["step"] == "lang" and out[0]["interactive"]["type"] == "list"
    rows = out[0]["interactive"]["action"]["sections"][0]["rows"]
    assert [r["id"] for r in rows] == ["lang_hi", "lang_en", "lang_pa", "lang_bn"]
    f, out, _ = step(config, f, msg(choice="lang_hi"))
    assert f["lang"] == "hi" and f["step"] == "location"
    assert len(out[0]["interactive"]["action"]["sections"][0]["rows"]) <= 10
    f, out, _ = step(config, f, msg(choice="d_ganganagar"))
    assert f["place"] == "श्रीगंगानगर" and f["step"] == "crop"
    f, out, _ = step(config, f, msg(choice="c_mustard"))
    assert f["crop"] == "mustard" and f["step"] == "stage"
    f, out, _ = step(config, f, msg(choice="s_flowering"))
    assert f["step"] == "time"
    titles = [b["reply"]["title"] for b in out[0]["interactive"]["action"]["buttons"]]
    assert titles == ["शाम 4 बजे", "शाम 5 बजे", "शाम 6 बजे"]
    f, out, _ = step(config, f, msg(choice="t_16"))
    assert f["step"] == "done" and f["active"] is True and f["alert_hour"] == 16
    assert "खतरा नहीं" in body_of(out) and "शाम 4 बजे" in body_of(out)


def test_all_button_and_row_titles_fit(config):
    f = {"phone": PHONE, "step": "stage", "lang": "en", "crop": "mustard", "place": "x"}
    for st, ch in [("lang", None), ("location", None), ("crop", None), ("stage", None), ("time", None)]:
        _, out, _ = step(config, {**f, "step": st}, msg("?"))
        i = out[0]["interactive"]
        titles = ([b["reply"]["title"] for b in i["action"]["buttons"]] if i["type"] == "button"
                  else [r["title"] for r in i["action"]["sections"][0]["rows"]])
        assert all(len(t) <= (20 if i["type"] == "button" else 24) for t in titles), st


def test_shared_location_is_used(config):
    f = {"phone": PHONE, "step": "location", "lang": "en"}
    f, out, _ = step(config, f, msg(type_="location", location=(29.9, 73.9, "My field")))
    assert (f["lat"], f["lon"], f["place"]) == ("29.9", "73.9", "My field") and f["step"] == "crop"


def test_unsupported_crop_offers_mustard(config):
    f = {"phone": PHONE, "step": "crop", "lang": "hi", "place": "x"}
    f, out, _ = step(config, f, msg(choice="c_wheat"))
    assert f["step"] == "crop" and "जल्द" in body_of(out)


def test_gibberish_during_setup_repeats_question(config):
    f2, out, _ = step(config, {"phone": PHONE, "step": "lang"}, msg("asdf"))
    assert f2["step"] == "lang" and out[0]["type"] == "interactive"


def test_alert_reply_buttons_and_text(config):
    f = {"phone": PHONE, "step": "done", "lang": "hi", "active": True}
    _, out, ev = step(config, f, msg(choice="not_done", type_="interactive"))
    assert ev["reply"] == "not_done" and ev["via"] == "button" and "KVK" in body_of(out)
    _, out, ev = step(config, f, msg("haan"))
    assert ev["reply"] == "done" and ev["via"] == "text"


DONE = {"phone": PHONE, "step": "done", "lang": "hi", "active": True, "place": "श्रीगंगानगर",
        "lat": "29.92", "lon": "73.88", "crop": "mustard", "stage": "flowering", "alert_hour": 17}


def test_change_opens_menu_and_edits_one_thing(config):
    f, out, _ = step(config, DONE, msg("बदलें"))
    assert out[0]["interactive"]["type"] == "list" and f["step"] == "done"
    f, out, _ = step(config, f, msg(choice="m_location"))
    assert f["step"] == "location" and f["editing"]
    f, out, _ = step(config, f, msg(choice="d_ludhiana"))
    assert f["step"] == "done" and "editing" not in f and f["place"] == "लुधियाना"
    assert "बदल गया" in body_of(out) and f["crop"] == "mustard"


def test_change_language_then_back_to_done(config):
    f, _, _ = step(config, DONE, msg(choice="m_lang"))
    f, out, _ = step(config, f, msg(choice="lang_en"))
    assert f["lang"] == "en" and f["step"] == "done" and "Updated" in body_of(out)


def test_change_time(config):
    f, _, _ = step(config, DONE, msg(choice="m_time"))
    f, out, _ = step(config, f, msg(choice="t_18"))
    assert f["alert_hour"] == 18 and f["step"] == "done" and "शाम 6 बजे" in body_of(out)


def test_change_crop_goes_through_stage(config):
    f, _, _ = step(config, DONE, msg(choice="m_crop"))
    f, _, _ = step(config, f, msg(choice="c_mustard"))
    f, out, _ = step(config, f, msg(choice="s_pod"))
    assert f["stage"] == "pod" and f["step"] == "done"


def test_commands_work_mid_question(config):
    stuck = {**DONE, "step": "crop"}  # e.g. left half-way through a change
    f, out, _ = step(config, stuck, msg("बदलें"))
    assert f["step"] == "done" and out[0]["interactive"]["type"] == "list"
    f, out, _ = step(config, stuck, msg("बंद"))
    assert f["active"] is False and "रोक दी" in body_of(out)


def test_change_during_first_setup_repeats_question(config):
    f, out, _ = step(config, {"phone": PHONE, "step": "location", "lang": "hi"}, msg("बदलें"))
    assert f["step"] == "location" and out[0]["interactive"]["type"] == "list"


def test_unnamed_pin_gets_friendly_place(config):
    f, _, _ = step(config, {"phone": PHONE, "step": "location", "lang": "hi"},
                   msg(type_="location", location=(22.5548, 88.3029, "")))
    assert f["place"] == "📍 आपकी लोकेशन (22.55, 88.30)"


@pytest.mark.parametrize("word,field,value", [("बंद", "active", False), ("resume", "active", True)])
def test_pause_resume(config, word, field, value):
    f2, out, _ = step(config, DONE, msg(word))
    assert f2[field] == value and len(out) == 1


def test_machine_language_is_translated_and_labelled(config):
    f = {"phone": PHONE, "step": "time", "lang": "pa", "crop": "mustard", "stage": "flowering", "place": "x"}
    f, out, _ = step(config, f, msg(choice="t_17"))
    body = body_of(out)
    assert body.startswith("(ਮਸ਼ੀਨ ਅਨੁਵਾਦ") and "[pa]" in body


def test_refused_translation_falls_back_to_hindi(config):
    def refuse(text, lang):
        raise TranslationRejected("x")
    f = {"phone": PHONE, "step": "done", "lang": "bn", "active": True}
    _, out, _ = step(config, f, msg("done"), tr=refuse)
    assert body_of(out).startswith("धन्यवाद")


def test_translate_guard_rejects_changed_numbers():
    class Fake:
        def translate_text(self, Text, SourceLanguageCode, TargetLanguageCode):
            return {"TranslatedText": Text.replace("500", "50")}
    with pytest.raises(TranslationRejected):
        translate("thiourea 500 ppm (500 g in 1000 litres)", "pa", client=Fake())
    assert numbers("1.6 °C at 7, 500 g") == ["1.6", "500", "7"]


def test_setup_finishes_without_forecast(config):
    f = {"phone": PHONE, "step": "time", "lang": "en", "crop": "mustard", "stage": "pod", "place": "x"}
    f, out, _ = step(config, f, msg(choice="t_16"), check=lambda f: None)
    assert f["step"] == "done" and "Couldn't get tonight" in body_of(out)


def test_old_records_count_as_set_up(config):
    _, out, ev = step(config, {"phone": PHONE, "lang": "hi"}, msg("done"))
    assert ev["reply"] == "done"


def test_key_per_phone(monkeypatch):
    monkeypatch.setenv("D360_API_KEY", "default")
    monkeypatch.setenv("D360_KEYS", '{"+919800000002": "friend"}')
    assert d360.key_for("919800000002") == "friend" and d360.key_for(PHONE) == "default"


def test_risky_night_at_setup_gives_first_action(config):
    risky = lambda f: ("alert", 1.6, "कल सुबह 7 बजे के आसपास")
    f = {"phone": PHONE, "step": "time", "lang": "hi", "crop": "mustard", "stage": "flowering", "place": "x"}
    _, out, _ = onboarding.handle(f, msg(choice="t_17"), config, risky, "2026-12-20T15:00", translator=fake_tr)
    assert "हल्की सिंचाई" in body_of(out) and "शाम 5 बजे आएगी" in body_of(out)
    _, out, _ = onboarding.handle(f, msg(choice="t_16"), config, risky, "2026-12-20T19:30", translator=fake_tr)
    assert "हल्की सिंचाई" in body_of(out) and "आएगी" not in body_of(out)


def test_whatsapp_signup_gets_whatsapp_channel(config):
    f = {"phone": PHONE, "step": "time", "lang": "hi", "crop": "mustard", "stage": "flowering", "place": "x"}
    f, _, _ = step(config, f, msg(choice="t_17"))
    assert f["channels"] == "whatsapp"
    f2, _, _ = step(config, {**f, "step": "time", "channels": "voice,whatsapp"}, msg(choice="t_17"))
    assert f2["channels"] == "voice,whatsapp"  # an existing choice is kept


def test_demo_tap_mid_setup_changes_nothing(config):
    f = {"phone": PHONE, "step": "crop", "lang": "hi", "place": "x"}
    f2, out, ev = step(config, f, msg(choice="demo_not_done", type_="interactive"))
    assert ev == {"reply": "not_done", "via": "button", "text": "", "demo": True}
    assert f2["step"] == "crop" and "डेमो" in body_of(out)


def test_machine_language_summary_is_translated_once(config):
    seen = []

    def tr(text, lang):
        seen.append(text)
        return f"[{lang}] {text}"
    f = {"phone": PHONE, "step": "done", "lang": "pa", "active": True, "place": "Sri Ganganagar",
         "crop": "mustard", "stage": "flowering", "alert_hour": 17, "lat": "1", "lon": "2"}
    f, _, _ = step(config, f, msg(choice="m_time"), tr=tr)
    seen.clear()
    _, out, _ = step(config, f, msg(choice="t_17"), tr=tr)
    body = body_of(out)
    # crop and stage go in as English words inside the one sentence that is translated
    assert "Mustard (Flowering)" in body and len([t for t in seen if "Updated" in t]) == 1


def test_translated_command_words_work(config):
    from services.onboarding import CHANGE, RESUME, STOP
    for w in ("ਬਦਲੋ", "পরিবর্তন", "“change”", "बदलें"):
        assert CHANGE.match(w), w
    for w in ("ਰੋਕੋ", "বন্ধ", "বন্ধ করুন", "stop"):
        assert STOP.match(w), w
    for w in ("ਸ਼ੁਰੂ", "ਰੈਜ਼ਿਊਮੇ", "শুরু", "পুনরায় শুরু করুন", "resume"):
        assert RESUME.match(w), w
