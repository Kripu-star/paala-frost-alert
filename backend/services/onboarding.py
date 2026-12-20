"""The WhatsApp conversation with one farmer (D-32, D-33).

A small state machine, one record per phone number (the subscribers table):

    (new) -> lang -> location -> crop -> stage -> time -> done

Each step asks one question with buttons or a list, so the farmer taps
instead of typing. After setup the farmer gets tonight's frost check at once,
and from then on an alert at the evening hour they chose, only when there is
risk. "बदलें" / "change" opens a settings menu (language, location, crop and
stage, time); "बंद" / "stop" pauses, "शुरू" / "resume" restarts.

Hindi and English are written by the team; Punjabi and Bengali go
through Amazon Translate (services/translate.py) and fall back to Hindi if a
translation is refused.

`handle()` is pure apart from the injected translator and live check: it
takes the farmer record and one inbound message and returns the new record
plus the messages to send. The webhook does the I/O.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Callable

from . import d360
from .crops import CropConfig
from .messenger import Reply, parse_reply
from .stage import estimate_sowing
from .translate import LABEL, MACHINE_LANGS, translate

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
LANGS = {"hi": "हिंदी", "en": "English", **MACHINE_LANGS}
# Only mustard has verified thresholds today; the others are shown as coming.
CROPS = {"c_mustard": "mustard", "c_wheat": None, "c_gram": None}
CROP_LABEL = {"c_mustard": ("🌼 Mustard", "🌼 सरसों"), "c_wheat": ("🌾 Wheat (soon)", "🌾 गेहूं (जल्द)"),
              "c_gram": ("🫘 Gram (soon)", "🫘 चना (जल्द)")}
HOURS = {"t_16": 16, "t_17": 17, "t_18": 18}
HOUR_LABEL = {16: ("4 pm", "शाम 4 बजे"), 17: ("5 pm", "शाम 5 बजे"), 18: ("6 pm", "शाम 6 बजे")}
MENU = {"m_lang": ("Language", "भाषा"), "m_location": ("Field location", "खेत की जगह"),
        "m_crop": ("Crop and stage", "फसल और अवस्था"), "m_time": ("Message time", "संदेश का समय")}
DEFAULT_HOUR = 17

T = {
    "welcome": ("Namaste! 🙏 I am *Paala Sahayak*. On the evening before a frost night I send you "
                "a warning and what to do.\n\nChoose your language:",
                "नमस्ते! 🙏 मैं *पाला सहायक* हूँ। पाले की रात से पहले वाली शाम मैं आपको चेतावनी "
                "और बचाव का तरीका भेजूँगा।\n\nभाषा चुनें / Choose language:"),
    "lang_btn": ("Language", "भाषा चुनें"),
    "ask_location": ("Where is your field? 📍\nBest: 📎 → *Location* → send your location.\n"
                     "Or pick your district from the list.",
                     "आपका खेत कहाँ है? 📍\nसबसे सही: 📎 → *Location* → अपनी लोकेशन भेजें।\n"
                     "या नीचे सूची से ज़िला चुनें।"),
    "district_btn": ("Pick district", "ज़िला चुनें"),
    "ask_crop": ("✅ Saved: {place}\n\nWhich crop have you sown?",
                 "✅ जगह दर्ज: {place}\n\nकौन सी फसल लगाई है?"),
    "crop_soon": ("Frost limits for this crop are still being verified; it is coming soon. "
                  "Pick mustard for now?",
                  "इस फसल के लिए पाला सीमा अभी जाँची जा रही है, जल्द जुड़ेगी। अभी सरसों चुनें?"),
    "ask_stage": ("What stage is the crop at now?", "फसल अभी किस अवस्था में है?"),
    "ask_time": ("At what time in the evening should I message you, if there is frost risk? "
                 "Earlier leaves daylight to irrigate.",
                 "पाले का खतरा हो तो शाम को किस समय संदेश भेजूँ? जल्दी का समय चुनें तो सिंचाई "
                 "के लिए उजाला रहेगा।"),
    "done": ("👍 All set! {crop} ({stage}), {place}.\nI check the weather every evening and "
             "message you at {time} only when there is danger.\n\n{tonight}\n\nType \"change\" "
             "to update anything, \"stop\" to pause.",
             "👍 सब तैयार! {crop} ({stage}), {place}।\nहर शाम मौसम जाँचूँगा और खतरा होने पर ही "
             "{time} संदेश भेजूँगा।\n\n{tonight}\n\nकुछ भी बदलना हो तो \"बदलें\", रोकना हो तो "
             "\"बंद\" लिखें।"),
    "updated": ("✅ Updated. {crop} ({stage}), {place}, message at {time}.",
                "✅ बदल गया। {crop} ({stage}), {place}, संदेश {time}।"),
    "menu": ("What would you like to change?", "क्या बदलना है?"),
    "menu_btn": ("Choose", "चुनें"),
    "tonight_ok": ("Tonight: no frost risk ✅ (low {temp}, {when})",
                   "आज रात: खतरा नहीं ✅ (सबसे कम {temp}, {when})"),
    "tonight_risk": ("⚠️ Frost risk tonight ({temp}, {when}). This evening: {action}",
                     "⚠️ आज रात पाले का खतरा है ({temp}, {when})। आज शाम: {action}"),
    "full_alert_at": ("The full alert with the voice note comes at {time}.",
                      "पूरी चेतावनी आवाज़ संदेश के साथ {time} आएगी।"),
    "tonight_unknown": ("Couldn't get tonight's forecast just now; I'll check again this evening.",
                        "आज का पूर्वानुमान अभी नहीं मिला, शाम को फिर जाँचूँगा।"),
    "ack_demo": ("Thanks! This was a demo alert (a replay of a past night), so your answer is "
                 "kept apart and not counted as a real reply.",
                 "धन्यवाद! यह डेमो अलर्ट था (पुरानी रात का दोबारा प्रसारण), इसलिए आपका जवाब असली "
                 "जवाबों में नहीं गिना जाएगा।"),
    "ack_done": ("Thank you! ✅ Saved: done.", "धन्यवाद! ✅ दर्ज हुआ: काम हो गया।"),
    "ack_not_done": ("Thanks, saved. For other options, check with your nearest KVK or "
                     "agriculture officer before tonight.",
                     "धन्यवाद, दर्ज हुआ। दूसरे उपायों के लिए आज रात से पहले अपने नज़दीकी KVK या "
                     "कृषि अधिकारी से सलाह लें।"),
    "paused": ("OK, alerts paused. Type \"resume\" to start again.",
               "ठीक है, चेतावनी रोक दी। फिर शुरू करने के लिए \"शुरू\" लिखें।"),
    "resumed": ("Alerts resumed ✅", "चेतावनी फिर शुरू ✅"),
    "help": ("I send frost alerts. \"change\" = update language, location, crop or time; "
             "\"stop\" = pause. For other questions, contact your nearest KVK.",
             "मैं पाले की चेतावनी भेजता हूँ। \"बदलें\" = भाषा, जगह, फसल या समय बदलें; \"बंद\" = "
             "रोकें। बाकी सवालों के लिए अपने नज़दीकी KVK से संपर्क करें।"),
}
# Hindi, English, Punjabi and Bengali words (the machine-translated help text tells
# Punjabi and Bengali farmers to type the translated word).
CHANGE = re.compile(r"^\s*[\"“”']?(बदलें|बदले|badle|badlo|change|settings|menu|मेनू|ਬਦਲੋ|ਬਦਲਾਅ|ਤਬਦੀਲੀ|পরিবর্তন|বদলান|বদল)[\"“”']?\s*$", re.I)
STOP = re.compile(r"^\s*[\"“”']?(बंद|band|stop|ਰੋਕੋ|ਬੰਦ|ਬੰਦ ਕਰੋ|বন্ধ|বন্ধ করুন|থামান|থামুন)[\"“”']?\s*$", re.I)
RESUME = re.compile(r"^\s*[\"“”']?(शुरू|shuru|resume|ਸ਼ੁਰੂ|ਮੁੜ ਸ਼ੁਰੂ|ਮੁੜ ਸ਼ੁਰੂ ਕਰੋ|ਰੈਜ਼ਿਊਮੇ|ਦੁਬਾਰਾ ਸ਼ੁਰੂ|শুরু|আবার শুরু|পুনরায় শুরু|পুনরায় শুরু করুন)[\"“”']?\s*$", re.I)

LiveCheck = Callable[[dict], "tuple[str, float, str] | None"]  # -> (level, min temp, when phrase)
Translator = Callable[[str, str], str]


class Conversation:
    """One turn of the conversation for one farmer."""

    def __init__(self, farmer: dict, msg: dict, cfg: CropConfig, live_check: LiveCheck,
                 now: str, translator: Translator):
        self.f, self.msg, self.cfg, self.live_check, self.now = farmer, msg, cfg, live_check, now
        self.tr = translator
        self.phone = msg["from"]
        self.out: list[dict] = []

    @property
    def lang(self) -> str:
        return self.f.get("lang", "hi")

    def text(self, en: str, hi: str, **kw) -> str:
        """Hindi or English as written; other languages machine translated, else Hindi."""
        if self.lang == "hi":
            return hi.format(**kw)
        if self.lang == "en":
            return en.format(**kw)
        try:
            return self.tr(en.format(**kw), self.lang)
        except Exception:  # noqa: BLE001 - a refused translation falls back to Hindi
            return hi.format(**kw)

    def t(self, key: str, **kw) -> str:
        return self.text(*T[key], **kw)

    def part(self, en: str, hi: str, **kw) -> str:
        """A piece to put inside a bigger sentence: Hindi or English as written, and English
        for machine-translated languages, so the whole sentence is translated once (a word
        translated alone and then translated again inside the sentence gets dropped)."""
        return (hi if self.lang == "hi" else en).format(**kw)

    def tp(self, key: str, **kw) -> str:
        return self.part(*T[key], **kw)

    def label(self, pair) -> str:
        return self.text(*pair)[:20]

    def say(self, body: str):
        self.out.append(d360.text_body(self.phone, body))

    # --- questions ---
    def ask_lang(self):
        rows = [(f"lang_{k}", v, None) for k, v in LANGS.items()]
        self.out.append(d360.list_body(self.phone, T["welcome"][1], "भाषा / Language", rows))

    def ask_location(self):
        rows = [(k, v[1] if self.lang == "hi" else v[0], None) for k, v in DISTRICTS.items()]
        self.out.append(d360.list_body(self.phone, self.t("ask_location"), self.label(T["district_btn"]), rows))

    def ask_crop(self):
        self.out.append(d360.interactive_body(self.phone, self.t("ask_crop", place=self.f.get("place", "")),
                                              [(k, self.label(v)) for k, v in CROP_LABEL.items()]))

    def ask_stage(self):
        crop = self.cfg.crop(self.f["crop"])
        buttons = [(f"s_{k}", (s.label["hi"] if self.lang == "hi" else self.label((s.label["en"], s.label["hi"])))[:20])
                   for k, s in crop.stages.items()]
        self.out.append(d360.interactive_body(self.phone, self.t("ask_stage"), buttons))

    def ask_time(self):
        self.out.append(d360.interactive_body(self.phone, self.t("ask_time"),
                                              [(k, self.label(HOUR_LABEL[h])) for k, h in HOURS.items()]))

    def ask_menu(self):
        rows = [(k, self.label(v), None) for k, v in MENU.items()]
        self.out.append(d360.list_body(self.phone, self.t("menu"), self.label(T["menu_btn"]), rows))

    # --- summaries ---
    def summary(self) -> dict:
        crop = self.cfg.crop(self.f["crop"])
        stage = crop.stage(self.f["stage"]).label
        hour = int(self.f.get("alert_hour", DEFAULT_HOUR))
        return {"crop": self.part(crop.names["en"], crop.names["hi"]),
                "stage": self.part(stage["en"], stage["hi"]),
                "place": self.f.get("place", ""), "time": self.part(*HOUR_LABEL[hour])}

    def finish_edit(self):
        self.f["step"] = "done"
        self.f.pop("editing", None)
        self.say(self.t("updated", **self.summary()))

    def finish_setup(self):
        self.f.update(step="done", active=True, subscribed_at=self.now)
        # Set up on WhatsApp: alerts come on WhatsApp. Missed-call sign-ups get "voice".
        self.f.setdefault("channels", "telegram" if self.phone.startswith("tg:") else "whatsapp")
        check = self.live_check(self.f)
        if check is None:
            tonight = self.tp("tonight_unknown")
        else:
            level, temp, when = check
            temp_s = f"{temp:.1f} °C".replace("-", "\u2212")
            if level == "alert":
                # Give the first action now: setup may happen after the farmer's alert hour.
                first = self.cfg.crop(self.f["crop"]).enabled_actions()[0].text
                tonight = self.tp("tonight_risk", temp=temp_s, when=when,
                                  action=self.part(first["en"], first["hi"]))
                hour = int(self.f.get("alert_hour", DEFAULT_HOUR))
                if int(self.now[11:13]) < hour:
                    tonight += "\n" + self.tp("full_alert_at", time=self.summary()["time"])
            else:
                tonight = self.tp("tonight_ok", temp=temp_s, when=when)
        body = self.t("done", tonight=tonight, **self.summary())
        if self.lang in LABEL:
            body = LABEL[self.lang] + "\n" + body
        self.say(body)

    # --- the turn ---
    def run(self, is_new: bool) -> dict | None:
        f, choice = self.f, self.msg.get("choice")
        text = (self.msg.get("text") or "").strip()
        step = f.get("step", "done")
        editing = bool(f.get("editing"))

        # A tap on a demo / replay alert: thank them, keep the answer apart, change nothing
        # else, at any step (and create no record for someone who hasn't set up).
        if choice in ("demo_done", "demo_not_done"):
            self.say(self.t("ack_demo"))
            return {"reply": choice.removeprefix("demo_"), "via": "button", "text": "", "demo": True}

        if is_new:
            self.f = {"phone": self.phone, "step": "lang", "created_at": self.now, "active": False}
            self.ask_lang()
            return None

        # Commands work at every step, so nobody gets stuck half-way through a question.
        set_up = bool(f.get("subscribed_at") or (f.get("crop") and f.get("stage") and f.get("lat")))
        if STOP.match(text):
            f["active"] = False
            self.say(self.t("paused"))
            return None
        if RESUME.match(text):
            f["active"] = set_up
            self.say(self.t("resumed"))
            return None
        if CHANGE.match(text):
            if set_up:                  # set up before: open the menu
                f["step"] = "done"
                f.pop("editing", None)
                self.ask_menu()
            else:                       # still in first setup: repeat the current question
                {"lang": self.ask_lang, "location": self.ask_location, "crop": self.ask_crop,
                 "stage": self.ask_stage, "time": self.ask_time}.get(step, self.ask_lang)()
            return None

        if step == "lang":
            if choice and choice.startswith("lang_") and choice[5:] in LANGS:
                f["lang"] = choice[5:]
                if editing:
                    self.finish_edit()
                else:
                    f["step"] = "location"
                    self.ask_location()
            else:
                self.ask_lang()
            return None

        if step == "location":
            loc = self.msg.get("location")
            if loc and loc[0] is not None:
                lat, lon, name = loc
                pin = self.text("📍 Your location", "📍 आपकी लोकेशन")
                f.update(lat=str(round(float(lat), 4)), lon=str(round(float(lon), 4)),
                         place=name or f"{pin} ({float(lat):.2f}, {float(lon):.2f})")
            elif choice in DISTRICTS:
                en, hi, lat, lon = DISTRICTS[choice]
                f.update(lat=str(lat), lon=str(lon), place=hi if self.lang == "hi" else en)
            else:
                self.ask_location()
                return None
            if editing:
                self.finish_edit()
            else:
                f["step"] = "crop"
                self.ask_crop()
            return None

        if step == "crop":
            if CROPS.get(choice):
                f["crop"], f["step"] = CROPS[choice], "stage"
                self.ask_stage()
            elif choice in CROPS:
                self.out.append(d360.interactive_body(self.phone, self.t("crop_soon"),
                                                      [("c_mustard", self.label(CROP_LABEL["c_mustard"]))]))
            else:
                self.ask_crop()
            return None

        if step == "stage":
            stage = (choice or "").removeprefix("s_")
            if stage not in self.cfg.crop(f["crop"]).stages:
                self.ask_stage()
                return None
            f["stage"] = stage
            # Remember when they said it, so the stage can move on by itself (D-36).
            f["stage_set_on"] = self.now[:10]
            sown = estimate_sowing(self.cfg.crop(f["crop"]), stage, date.fromisoformat(self.now[:10]))
            if sown:
                f["sown_on"] = sown.isoformat()
            if editing:
                self.finish_edit()
            else:
                f["step"] = "time"
                self.ask_time()
            return None

        if step == "time":
            if choice not in HOURS:
                self.ask_time()
                return None
            f["alert_hour"] = HOURS[choice]
            if editing:
                self.finish_edit()
            else:
                self.finish_setup()
            return None

        # step == "done": alerts are running
        if choice in MENU:
            f["editing"] = True
            f["step"] = {"m_lang": "lang", "m_location": "location", "m_crop": "crop", "m_time": "time"}[choice]
            {"m_lang": self.ask_lang, "m_location": self.ask_location, "m_crop": self.ask_crop,
             "m_time": self.ask_time}[choice]()
            return None
        if choice in ("done", "not_done") or (text and parse_reply(text) is not Reply.UNKNOWN):
            reply = Reply(choice) if choice in ("done", "not_done") else parse_reply(text)
            self.say(self.t("ack_done" if reply is Reply.DONE else "ack_not_done"))
            return {"reply": reply.value, "via": "button" if choice else "text", "text": text[:500]}
        if text or choice:
            self.say(self.t("help"))
        return None


def handle(farmer: dict | None, msg: dict, cfg: CropConfig, live_check: LiveCheck, now: str,
           translator: Translator = translate) -> tuple[dict | None, list[dict], dict | None]:
    """Returns (farmer record, outbound message bodies, reply event or None).

    The record is None when there is nothing to save (a demo tap from someone new)."""
    conv = Conversation(dict(farmer or {}), msg, cfg, live_check, now, translator)
    reply = conv.run(is_new=farmer is None)
    if farmer is None and not conv.f.get("step"):
        return None, conv.out, reply
    return conv.f, conv.out, reply
