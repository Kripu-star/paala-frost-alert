"""Turn a frost decision into the farmer's message (D-02, D-26, D-30).

The text is built from fixed templates and the actions in data/crops.yaml, so
an alert never depends on an AI service. Doses and the safety line are copied
word for word. Optionally (services/writer.py) Bedrock may reword the opening
sentence only; the actions and the safety line are never sent to it.

Three renderings of one message:
- `AlertMessage` fields, for the web demo API.
- `whatsapp_text()`, plain text for WhatsApp.
- `speech_text()`, what Polly reads aloud (units spelled out).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .crops import Crop
from .frost_rule import Assessment, Level

LANGS = ("hi", "en")

LEAD = {
    "en": ("Frost risk tonight for your {crop} ({stage}). The forecast low is "
           "{temp} {when}. Act this evening:"),
    "hi": ("आज रात आपकी {crop} ({stage}) पर पाले का खतरा है। {when} "
           "तापमान {temp} तक गिर सकता है। आज शाम ये करें:"),
}
REPLY_PROMPT = {
    "en": "Reply DONE when you have acted, or NOT DONE if you could not.",
    "hi": "काम हो जाने पर \"हो गया\" लिखें, न हो पाए तो \"नहीं\" लिखें।",
}
# Reply buttons (WhatsApp interactive message): a tap instead of free text.
BUTTONS = {
    "hi": (("done", "✅ हो गया"), ("not_done", "❌ नहीं हो पाया")),
    "en": (("done", "✅ Done"), ("not_done", "❌ Could not do it")),
}
TAP_PROMPT = {"hi": "काम हो जाने पर नीचे बटन दबाएँ।", "en": "Tap a button below when you have acted."}
SIGN_OFF = {"en": "Paala frost alert", "hi": "पाला चेतावनी (Paala)"}

# Spoken at the end of a phone call alert, where the farmer answers on the keypad.
KEYPAD_PROMPT = {
    "en": "Press 1 when you have acted. Press 2 if you could not.",
    "hi": "काम हो जाने पर 1 दबाएं। न हो पाए तो 2 दबाएं।",
}

HOUR = {"en": "o'clock", "hi": "बजे"}

# What Polly should say instead of symbols it reads badly.
SPOKEN = {
    "en": [("\u2212", "minus "), ("°C", " degrees Celsius"), ("ppm", " p p m"),
           ("%", " percent"), ("KVK", "K V K"), ("IMD", "I M D")],
    "hi": [("\u2212", "माइनस "), ("°C", " डिग्री सेल्सियस"), ("ppm", " पी पी एम"),
           ("%", " प्रतिशत"), ("KVK", "के वी के"), ("(IMD)", ""), ("IMD", "मौसम विभाग")],
}


@dataclass(frozen=True)
class ActionText:
    id: str
    text: str
    source: str
    verbatim: bool
    safety: str | None


@dataclass(frozen=True)
class AlertMessage:
    lang: str
    text: str                 # opening sentence
    actions: tuple[ActionText, ...]
    generated_by: str         # "config" or "bedrock"

    def with_lead(self, text: str, generated_by: str) -> "AlertMessage":
        return AlertMessage(self.lang, text, self.actions, generated_by)


def when_phrase(t, lang: str) -> str:
    """When the coldest hour falls, as the farmer reads it in the evening.

    The night runs from evening to morning, so an hour before noon is
    tomorrow morning and a later hour is tonight.
    """
    h = t.hour
    h12 = h % 12 or 12
    if h == 0:
        return {"en": "around midnight", "hi": "आधी रात के आसपास"}[lang]
    if h < 5:
        return {"en": f"late tonight around {h12} am",
                "hi": f"आज देर रात {h12} बजे के आसपास"}[lang]
    if h < 12:
        return {"en": f"tomorrow morning around {h12} am",
                "hi": f"कल सुबह {h12} बजे के आसपास"}[lang]
    return {"en": f"tonight around {h12} pm",
            "hi": f"आज रात {h12} बजे के आसपास"}[lang]


def format_temp(value: float) -> str:
    return f"{value:.1f}".replace("-", "\u2212") + " °C"


def build_message(a: Assessment, crop: Crop, lang: str = "hi") -> AlertMessage | None:
    """The message for an ALERT, or None when nothing should be sent."""
    if a.level is not Level.ALERT:
        return None
    if lang not in LANGS:
        raise ValueError(f"Unsupported language {lang!r}; use one of {LANGS}")
    stage = crop.stage(a.stage)
    crop_name = crop.names[lang] if lang != "en" else crop.names["en"].lower()
    stage_name = stage.label[lang] if lang != "en" else stage.label["en"].lower()
    lead = LEAD[lang].format(crop=crop_name, stage=stage_name,
                             temp=format_temp(a.min_temp_c), when=when_phrase(a.min_temp_time, lang))
    actions = tuple(
        ActionText(x.id, x.text[lang], x.source, x.verbatim,
                   x.safety[lang] if x.safety else None)
        for x in crop.enabled_actions()
    )
    return AlertMessage(lang, lead, actions, "config")


def whatsapp_text(m: AlertMessage, buttons: bool = False) -> str:
    lines = [f"❄️ *{SIGN_OFF[m.lang]}*", "", m.text, ""]
    for i, act in enumerate(m.actions, 1):
        lines.append(f"{i}. {act.text}")
        if act.safety:
            lines.append(f"   ⚠️ {act.safety}")
    lines += ["", (TAP_PROMPT if buttons else REPLY_PROMPT)[m.lang]]
    return "\n".join(lines)


def speech_text(m: AlertMessage, prompt: str | None = None) -> str:
    """The alert as Polly should read it; `prompt` replaces the closing reply line
    (a phone call asks for a keypress instead of a typed reply)."""
    parts = [m.text]
    for i, act in enumerate(m.actions, 1):
        parts.append(f"{i}. {act.text}")
        if act.safety:
            parts.append(act.safety)
    parts.append(prompt or REPLY_PROMPT[m.lang])
    text = " ".join(parts)
    # "07:00" is read digit by digit; say "7 बजे" / "7 o'clock" instead.
    text = re.sub(r"\b0?(\d{1,2}):00\b", r"\1 " + HOUR[m.lang], text)
    for symbol, spoken in SPOKEN[m.lang]:
        text = text.replace(symbol, spoken)
    return text
