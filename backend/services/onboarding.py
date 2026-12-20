"""The WhatsApp conversation with one farmer (D-32).

A small state machine, one record per phone number (the subscribers table):

    (new) -> lang -> location -> crop -> stage -> done

Each step asks one question with buttons or a list, so the farmer taps
instead of typing. After setup, the farmer gets tonight's frost check at
once and the evening alerts from then on. Words the farmer can type at any
time: "बदलें" / "change" (crop and stage again), "बंद" / "stop", "शुरू" /
"resume".

`handle()` is pure: it takes the farmer record and one inbound message and
returns the new record plus the messages to send. The webhook does the I/O.
"""

from __future__ import annotations

import re
from typing import Callable

from . import d360
from .crops import CropConfig
from .messenger import Reply, parse_reply

# Mustard-belt districts with a representative point (district HQ).
DISTRICTS = {
    "d_ganganagar": ("Sri Ganganagar", "श्रीगंगानगर", 29.92, 73.88),
    "d_hanumangarh": ("Hanumangarh", "हनुमानगढ़", 29.58, 74.33),
    "d_bharatpur": ("Bharatpur", "भरतपुर", 27.22, 77.49),
    "d_alwar": ("Alwar", "अलवर", 27.55, 76.60),
    "d_bathinda": ("Bathinda", "बठिंडा", 30.21, 74.95),
    "d_ludhiana": ("Ludhiana", "लुधियाना", 30.90, 75.85),
    "d_amritsar": ("Amritsar", "अमृतसर", 31.63, 74.87),
    "d_patiala": ("Patiala", "पटियाला", 30.34, 76.39),
    "d_hisar": ("Hisar", "हिसार", 29.15, 75.72),
    "d_sirsa": ("Sirsa", "सिरसा", 29.53, 75.03),
}
# Only mustard has verified thresholds today; the others are shown as coming.
CROPS = {"c_mustard": "mustard", "c_wheat": None, "c_gram": None}
CROP_LABEL = {"hi": {"c_mustard": "🌼 सरसों", "c_wheat": "🌾 गेहूं (जल्द)", "c_gram": "🫘 चना (जल्द)"},
              "en": {"c_mustard": "🌼 Mustard", "c_wheat": "🌾 Wheat (soon)", "c_gram": "🫘 Gram (soon)"}}

T = {
    "welcome": {"hi": "नमस्ते! 🙏 मैं *पाला सहायक* हूँ। पाले की रात से पहले वाली शाम मैं आपको "
                      "चेतावनी और बचाव का तरीका भेजूँगा।\n\nभाषा चुनें / Choose language:",
                "en": None},
    "ask_location": {"hi": "आपका खेत कहाँ है? 📍\nसबसे सही: 📎 → *Location* → अपनी लोकेशन भेजें।\n"
                           "या नीचे सूची से ज़िला चुनें।",
                     "en": "Where is your field? 📍\nBest: 📎 → *Location* → send your location.\n"
                           "Or pick your district from the list."},
    "district_btn": {"hi": "ज़िला चुनें", "en": "Pick district"},
    "ask_crop": {"hi": "✅ जगह दर्ज: {place}\n\nकौन सी फसल लगाई है?",
                 "en": "✅ Saved: {place}\n\nWhich crop have you sown?"},
    "crop_soon": {"hi": "इस फसल के लिए पाला सीमा अभी जाँची जा रही है, जल्द जुड़ेगी। अभी सरसों चुनें?",
                  "en": "Frost limits for this crop are still being verified; it is coming soon. "
                        "Pick mustard for now?"},
    "ask_stage": {"hi": "फसल अभी किस अवस्था में है?", "en": "What stage is the crop at now?"},
    "done": {"hi": "👍 सब तैयार! {crop} ({stage}), {place}।\nहर शाम 5:30 बजे मौसम जाँचूँगा और "
                   "खतरा होने पर ही संदेश भेजूँगा।\n\n{tonight}\n\nबदलना हो तो \"बदलें\", "
                   "रोकना हो तो \"बंद\" लिखें।",
             "en": "👍 All set! {crop} ({stage}), {place}.\nI check the weather every evening at "
                   "5:30 and message you only when there is danger.\n\n{tonight}\n\nType "
                   "\"change\" to update, \"stop\" to pause."},
    "tonight_ok": {"hi": "आज रात: खतरा नहीं ✅ (सबसे कम {temp}, {when})",
                   "en": "Tonight: no frost risk ✅ (low {temp}, {when})"},
    "tonight_risk": {"hi": "⚠️ आज रात पाले का खतरा है ({temp}, {when})। थोड़ी देर में पूरी चेतावनी भेजता हूँ।",
                     "en": "⚠️ Frost risk tonight ({temp}, {when}). Full alert follows shortly."},
    "tonight_unknown": {"hi": "आज का पूर्वानुमान अभी नहीं मिला, शाम को फिर जाँचूँगा।",
                        "en": "Couldn't get tonight's forecast just now; I'll check again this evening."},
    "ack_done": {"hi": "धन्यवाद! ✅ दर्ज हुआ: काम हो गया।",
                 "en": "Thank you! ✅ Saved: done."},
    "ack_not_done": {"hi": "धन्यवाद, दर्ज हुआ। दूसरे उपायों के लिए आज रात से पहले अपने नज़दीकी "
                           "KVK या कृषि अधिकारी से सलाह लें।",
                     "en": "Thanks, saved. For other options, check with your nearest KVK or "
                           "agriculture officer before tonight."},
    "paused": {"hi": "ठीक है, चेतावनी रोक दी। फिर शुरू करने के लिए \"शुरू\" लिखें।",
               "en": "OK, alerts paused. Type \"resume\" to start again."},
    "resumed": {"hi": "चेतावनी फिर शुरू ✅", "en": "Alerts resumed ✅"},
    "help": {"hi": "मैं पाले की चेतावनी भेजता हूँ। \"बदलें\" = फसल/अवस्था बदलें, \"बंद\" = रोकें। "
                   "बाकी सवालों के लिए अपने नज़दीकी KVK से संपर्क करें।",
             "en": "I send frost alerts. \"change\" = update crop/stage, \"stop\" = pause. "
                   "For other questions, contact your nearest KVK."},
}
LANG_BUTTONS = (("lang_hi", "हिंदी"), ("lang_en", "English"))
CHANGE = re.compile(r"^\s*(बदलें|बदले|badle|badlo|change)\s*$", re.I)
STOP = re.compile(r"^\s*(बंद|band|stop)\s*$", re.I)
RESUME = re.compile(r"^\s*(शुरू|shuru|resume)\s*$", re.I)

LiveCheck = Callable[[dict], "tuple[str, float, str] | None"]  # -> (level, min temp, when phrase)


def _t(key: str, lang: str, **kw) -> str:
    text = T[key].get(lang) or T[key]["hi"]
    return text.format(**kw) if kw else text


def handle(farmer: dict | None, msg: dict, cfg: CropConfig, live_check: LiveCheck,
           now: str) -> tuple[dict, list[dict], dict | None]:
    """Returns (farmer record, outbound message bodies, reply event or None)."""
    phone = msg["from"]
    f = dict(farmer or {})
    out: list[dict] = []
    lang = f.get("lang", "hi")
    step = f.get("step", "done" if farmer else None)  # records made before D-32 count as set up
    choice, text = msg.get("choice"), (msg.get("text") or "").strip()

    def say(body: str):
        out.append(d360.text_body(phone, body))

    def ask_location():
        rows = [(k, v[1] if lang == "hi" else v[0], None) for k, v in DISTRICTS.items()]
        out.append(d360.list_body(phone, _t("ask_location", lang), _t("district_btn", lang), rows))

    def ask_crop(place):
        out.append(d360.interactive_body(phone, _t("ask_crop", lang, place=place),
                                         [(k, CROP_LABEL[lang][k]) for k in CROPS]))

    def ask_stage():
        crop = cfg.crop(f["crop"])
        out.append(d360.interactive_body(phone, _t("ask_stage", lang),
                                         [(f"s_{k}", s.label[lang][:20]) for k, s in crop.stages.items()]))

    if step is None:  # first message ever
        f = {"phone": phone, "step": "lang", "created_at": now, "active": False}
        out.append(d360.interactive_body(phone, _t("welcome", "hi"), LANG_BUTTONS))
        return f, out, None

    if step == "lang":
        if choice in ("lang_hi", "lang_en"):
            f["lang"] = lang = choice[-2:]
            f["step"] = "location"
            ask_location()
        else:
            out.append(d360.interactive_body(phone, _t("welcome", "hi"), LANG_BUTTONS))
        return f, out, None

    if step == "location":
        if msg.get("location") and msg["location"][0] is not None:
            lat, lon, name = msg["location"]
            f.update(lat=str(round(float(lat), 4)), lon=str(round(float(lon), 4)),
                     place=name or f"{float(lat):.2f}, {float(lon):.2f}")
        elif choice in DISTRICTS:
            en, hi, lat, lon = DISTRICTS[choice]
            f.update(lat=str(lat), lon=str(lon), place=hi if lang == "hi" else en)
        else:
            ask_location()
            return f, out, None
        f["step"] = "crop"
        ask_crop(f["place"])
        return f, out, None

    if step == "crop":
        if CROPS.get(choice):
            f["crop"], f["step"] = CROPS[choice], "stage"
            ask_stage()
        elif choice in CROPS:
            out.append(d360.interactive_body(phone, _t("crop_soon", lang),
                                             [("c_mustard", CROP_LABEL[lang]["c_mustard"])]))
        else:
            ask_crop(f.get("place", ""))
        return f, out, None

    if step == "stage":
        crop = cfg.crop(f["crop"])
        stage = (choice or "").removeprefix("s_")
        if stage not in crop.stages:
            ask_stage()
            return f, out, None
        f.update(stage=stage, step="done", active=True, subscribed_at=now)
        check = live_check(f)
        if check is None:
            tonight = _t("tonight_unknown", lang)
        else:
            level, temp, when = check
            tonight = _t("tonight_risk" if level == "alert" else "tonight_ok", lang,
                         temp=f"{temp:.1f} °C".replace("-", "\u2212"), when=when)
        say(_t("done", lang, crop=crop.names[lang] if lang != "en" else crop.names["en"],
               stage=crop.stage(stage).label[lang], place=f.get("place", ""), tonight=tonight))
        return f, out, None

    # step == "done": alerts are running
    if choice in ("done", "not_done") or (text and parse_reply(text) is not Reply.UNKNOWN):
        reply = Reply(choice) if choice in ("done", "not_done") else parse_reply(text)
        say(_t("ack_done" if reply is Reply.DONE else "ack_not_done", lang))
        return f, out, {"reply": reply.value, "via": "button" if choice else "text", "text": text[:500]}
    if CHANGE.match(text):
        f["step"] = "crop"
        ask_crop(f.get("place", ""))
    elif STOP.match(text):
        f["active"] = False
        say(_t("paused", lang))
    elif RESUME.match(text):
        f["active"] = True
        say(_t("resumed", lang))
    elif text or choice:
        say(_t("help", lang))
    return f, out, None
