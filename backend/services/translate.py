"""Other Indian languages through Amazon Translate (D-33).

Hindi and English are written by the team. Punjabi and Bengali are
machine translated from the English text and labelled as such. Guard: every
number in the source (doses, temperatures, times) must appear unchanged in the
translation, otherwise TranslationRejected is raised and the caller falls back
to Hindi. Results are cached per Lambda container.
"""

from __future__ import annotations

import re

MACHINE_LANGS = {"pa": "ਪੰਜਾਬੀ", "bn": "বাংলা"}  # Marathi dropped: Translate omitted the time (D-33)
LABEL = {"pa": "(ਮਸ਼ੀਨ ਅਨੁਵਾਦ · machine translated)", "bn": "(মেশিন অনুবাদ · machine translated)",
         "mr": "(यंत्र अनुवाद · machine translated)"}
_NUM = re.compile(r"\d+(?:\.\d+)?")
# Native digits (Devanagari, Bengali, Gurmukhi, Gujarati) -> ASCII, so 1.6 written as ১.৬ still matches.
_DIGITS = str.maketrans({chr(base + i): str(i) for base in (0x966, 0x9E6, 0xA66, 0xAE6) for i in range(10)})
_HOUR = re.compile(r"\b(\d{1,2}) (am|pm)\b")
_cache: dict[tuple[str, str], str] = {}


class TranslationRejected(ValueError):
    """The translation dropped or changed a number."""


def numbers(text: str) -> list[str]:
    return sorted(_NUM.findall(text))


def _clock(text: str) -> str:
    """'7 am' -> '07:00', '11 pm' -> '23:00': translators keep clock times, not '7 am'."""
    def repl(m):
        h = int(m.group(1)) % 12 + (12 if m.group(2) == "pm" else 0)
        return f"{h:02d}:00"
    return _HOUR.sub(repl, text)


def translate(text: str, lang: str, client=None) -> str:
    """English -> lang, keeping every number exactly (native digits become ASCII)."""
    if lang == "en" or not text:
        return text
    text = _clock(text)
    key = (lang, text)
    if key in _cache:
        return _cache[key]
    if client is None:
        import boto3
        client = boto3.client("translate")
    out = client.translate_text(Text=text, SourceLanguageCode="en",
                                TargetLanguageCode=lang)["TranslatedText"].translate(_DIGITS)
    if numbers(out) != numbers(text):
        raise TranslationRejected(f"numbers changed in {lang} translation")
    _cache[key] = out
    return out
