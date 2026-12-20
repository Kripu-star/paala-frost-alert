"""Lambda: the evening frost check (EventBridge Scheduler, 17:30 IST daily).

For every subscriber in DynamoDB: fetch tonight's forecast for their field,
run the frost rule for their crop and stage, and on an ALERT send the message
on WhatsApp (Twilio) followed by the Hindi voice note. Every decision is
stored in the alerts table, including nights with no alert.

Manual run for a demo: invoke with {"scenario": "ganganagar-2026-01-13"} to
send the replay of that real night instead of tonight's forecast; add
"phone": "+91..." to send it to one farmer only. The message
is then clearly marked as a replay.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.crops import load_config  # noqa: E402
from services.forecast import fetch_live, night_window, parse_hourly  # noqa: E402
from services.frost_rule import InsufficientData, Level, assess  # noqa: E402
from services.messages import BUTTONS, KEYPAD_PROMPT, build_message, speech_text, whatsapp_text  # noqa: E402
from services.messenger import (  # noqa: E402
    MessengerError, Recipient, place_call, send_message, voice_route_url,
)
from services import d360, telegram  # noqa: E402
from services.secrets import load_twilio_env  # noqa: E402
from services.stage import refresh as refresh_stage  # noqa: E402
from services.translate import LABEL, MACHINE_LANGS, translate  # noqa: E402
from services.writer import maybe_reword  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
SCENARIOS = {"ganganagar-2026-01-13": ("ganganagar-2026-01-13.json", date(2026, 1, 13))}
REPLAY_NOTE = {"hi": "[डेमो: 13 जनवरी 2026 की असली रात का दोबारा प्रसारण]",
               "en": "[Demo: replay of the real night of 13 Jan 2026]"}


def _data_dir() -> Path:
    for p in (ROOT / "data", ROOT.parent / "data"):
        if (p / "crops.yaml").exists():
            return p
    raise FileNotFoundError("data/crops.yaml not found")


def _tables():
    import boto3
    db = boto3.resource("dynamodb")
    return db.Table(os.environ["SUBSCRIBERS_TABLE"]), db.Table(os.environ["ALERTS_TABLE"])


# Twilio's answers when free text is not allowed and only a template may go:
# 63016 outside the 24-hour window; 21654 on trial accounts, which send
# templates only.
TEMPLATE_ONLY_ERRORS = ("63016", "21654")
# WhatsApp caps a template body at 1024 characters, variables included.
TEMPLATE_VAR_MAX = 900


def template_variable(text: str) -> str:
    """The alert as one template variable: WhatsApp refuses newlines and tabs
    inside a variable, so lines are joined with ' | ' and long text is cut."""
    parts = [" ".join(line.split()) for line in text.splitlines()]
    flat = " | ".join(p for p in parts if p)
    if len(flat) > TEMPLATE_VAR_MAX:
        flat = flat[:TEMPLATE_VAR_MAX - 1].rstrip() + "…"
    return flat


def _send(phone: str, *, body: str | None = None, media_url: str | None = None,
          buttons=None) -> dict:
    if os.environ.get("D360_API_KEY"):  # 360dialog sandbox (D-31)
        try:
            if body and buttons and len(body) <= d360.MAX_BUTTON_BODY:
                msg = d360.interactive_body(phone, body, buttons)
            elif body:
                msg = d360.text_body(phone, body)
            else:
                msg = d360.audio_body(phone, media_url)
            try:
                return {"sid": d360.send(msg), "status": "sent", "provider": "360dialog",
                        **({"buttons": True} if msg["type"] == "interactive" else {})}
            except d360.D360Error as e:
                if msg["type"] != "interactive" or "429" in str(e):
                    raise
                print(json.dumps({"event": "buttons_refused", "detail": str(e)[:200]}))
                return {"sid": d360.send(d360.text_body(phone, body)), "status": "sent",
                        "provider": "360dialog", "buttons": False}
        except d360.D360Error as e:
            return {"error": str(e)[:200], "provider": "360dialog"}
    try:
        r = send_message(Recipient(phone, is_demo=False), body=body, media_url=media_url)
        return {"sid": r.message_sid, "status": r.status}
    except MessengerError as e:
        sid = os.environ.get("TWILIO_ALERT_CONTENT_SID")
        if any(code in str(e) for code in TEMPLATE_ONLY_ERRORS) and sid and body:
            # The template's {{1}} carries the whole alert.
            try:
                r = send_message(Recipient(phone, is_demo=False), content_sid=sid,
                                 content_variables={"1": template_variable(body)})
            except MessengerError as e2:
                return {"error": str(e2)[:200], "template": True}
            return {"sid": r.message_sid, "status": r.status, "template": True}
        return {"error": str(e)[:200]}


def _demo_ids(buttons, scenario: str | None):
    """A replay or demo alert gets its own button ids (demo_done / demo_not_done), so a
    tap on it is stored as a demo answer, never as a farmer's real reply."""
    return tuple((f"demo_{i}", t) for i, t in buttons) if scenario else buttons


def _render(a, crop, lang: str, use_buttons: bool, scenario: str | None):
    """(WhatsApp text, reply buttons, message used for the voice note) in the farmer's language.

    Hindi and English are written by the team; other languages are machine translated
    from English (D-33) and fall back to Hindi if Amazon Translate changes a number.
    """
    if lang in MACHINE_LANGS:
        try:
            m = maybe_reword(build_message(a, crop, "en"), a.min_temp_c)
            body = whatsapp_text(m, buttons=use_buttons)
            if scenario:
                body = REPLAY_NOTE["en"] + "\n\n" + body
            text = LABEL[lang] + "\n" + translate(body, lang)
            buttons = tuple((i, translate(t, lang)[:20]) for i, t in BUTTONS["en"])
            return text, _demo_ids(buttons, scenario), build_message(a, crop, "hi")
        except Exception as e:  # noqa: BLE001 - fall back to Hindi
            print(json.dumps({"event": "translation_fallback", "lang": lang, "type": type(e).__name__}))
            lang = "hi"
    m = maybe_reword(build_message(a, crop, lang), a.min_temp_c)
    text = whatsapp_text(m, buttons=use_buttons)
    if scenario:
        text = REPLAY_NOTE[lang] + "\n\n" + text
    return text, _demo_ids(BUTTONS[lang], scenario), m


DEFAULT_CHANNELS = "whatsapp,voice"


def channels_for(sub: dict) -> set[str]:
    """Which channels reach this farmer: the subscriber's own `channels`, else
    ALERT_CHANNELS, else both. A phone call needs no smartphone and no reading."""
    if telegram.is_telegram(sub.get("phone", "")):
        return {"telegram"}  # a Telegram chat can only be reached on Telegram
    raw = sub.get("channels") or os.environ.get("ALERT_CHANNELS") or DEFAULT_CHANNELS
    if isinstance(raw, str):
        raw = raw.split(",")
    return {c.strip().lower() for c in raw if c.strip()}


def _call(phone: str, m, lang: str, alert_id: str, replay: bool, from_number: str = "") -> dict:
    """Ring the farmer and play the alert, ending with 'press 1 / press 2'."""
    base = os.environ.get("PUBLIC_API_URL")
    if not (base and os.environ.get("AUDIO_BUCKET")):
        return {"skipped": "PUBLIC_API_URL or AUDIO_BUCKET not set"}
    try:
        from services.voice import audio_key, voice_note_url
        spoken = speech_text(m, KEYPAD_PROMPT[lang])
        if replay:
            spoken = REPLAY_NOTE[lang].strip("[]") + ("। " if lang == "hi" else ". ") + spoken
        voice_note_url(spoken, lang)  # synthesise once and keep it in S3
        digest = audio_key(spoken, lang).rsplit("/", 1)[-1].removesuffix(".mp3")
        r = place_call(Recipient(phone, is_demo=False),
                       voice_route_url(base, "/voice/alert", alert_id, lang, digest),
                       **({"from_number": from_number} if from_number else {}))
        return {"sid": r.message_sid, "status": r.status}
    except MessengerError as e:
        return {"error": str(e)[:200]}
    except Exception as e:  # noqa: BLE001 - a failed call must not stop the WhatsApp alert
        return {"error": type(e).__name__}


def _send_telegram(key: str, text: str, buttons, m) -> dict:
    """The alert with reply buttons, then the voice note, on Telegram (D-35)."""
    try:
        sid = telegram.send(d360.interactive_body(key, text, buttons))
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:200], "provider": "telegram"}
    result = {"sid": sid, "status": "sent", "provider": "telegram"}
    if os.environ.get("AUDIO_BUCKET"):
        try:
            from services.voice import voice_note_url
            telegram.send(d360.audio_body(key, voice_note_url(speech_text(m), m.lang)))
            result["voice"] = "sent"
        except Exception as e:  # noqa: BLE001 - the text alert already went out
            result["voice"] = type(e).__name__
    return result


def check_subscriber(sub: dict, cfg, scenario: str | None, now: datetime) -> dict:
    crop = cfg.crop(sub.get("crop", "mustard"))
    stage, lang = sub.get("stage", "flowering"), sub.get("lang", "hi")
    if scenario:
        file, night_of = SCENARIOS[scenario]
        raw = json.loads((_data_dir() / "scenarios" / file).read_text(encoding="utf-8"))
        points = parse_hourly(raw, "_previous_day1")
    else:
        night_of = now.date()
        points = parse_hourly(fetch_live(float(sub["lat"]), float(sub["lon"]), forecast_days=2))
    night = night_window(points, night_of, cfg.rule.night_start_hour, cfg.rule.night_end_hour)
    who = sub.get("farmer_id") or sub["phone"][-4:]
    record = {"alert_id": f"{'replay' if scenario else 'live'}-{night_of}-{who}-{now:%H%M%S}",
              "created_at": now.strftime("%Y-%m-%dT%H:%M"), "kind": "replay" if scenario else "live",
              "phone": sub["phone"], "place": sub.get("place", ""), "night_of": night_of.isoformat(),
              "crop": crop.key, "stage": stage}
    if sub.get("farmer_id"):
        record["farmer_id"] = sub["farmer_id"]
    try:
        a = assess(night, crop, stage, cfg.rule)
    except InsufficientData as e:
        return {**record, "level": "unknown", "error": str(e)[:200]}
    record.update(level=a.level.value, min_temp_c=str(a.min_temp_c))
    if a.level is not Level.ALERT:
        return record
    use_buttons = bool(os.environ.get("D360_API_KEY")) or telegram.is_telegram(sub["phone"])
    text, buttons, m = _render(a, crop, lang, use_buttons, scenario)
    record["message"] = text
    channels = channels_for(sub)
    if "telegram" in channels:
        record["text_result"] = _send_telegram(sub["phone"], text, buttons, m)
        return record
    if "voice" in channels:  # a phone call: no smartphone or reading needed
        record["call_result"] = _call(sub["phone"], m, m.lang, record["alert_id"], bool(scenario),
                                      sub.get("twilio_number", ""))
    if "whatsapp" not in channels:
        return record
    record["text_result"] = _send(sub["phone"], body=text, buttons=buttons if use_buttons else None)
    # A template means free text was refused, so a voice note (media, not a
    # template) would be refused too: skip it rather than log a sure failure.
    if record["text_result"].get("template"):
        record["voice_result"] = {"skipped": "template only: no media outside the 24-hour window"}
    elif os.environ.get("AUDIO_BUCKET") and "error" not in record["text_result"]:
        try:
            from services.voice import voice_note_url
            record["voice_result"] = _send(sub["phone"], media_url=voice_note_url(speech_text(m), m.lang))
        except Exception as e:  # noqa: BLE001 - the text alert already went out
            record["voice_result"] = {"error": type(e).__name__}
    return record


STAGE_NOTE = {
    "hi": "🌱 आपकी {crop} अब शायद \"{stage}\" की अवस्था में होगी, आज से उसी के हिसाब से जाँच "
          "करूँगा। गलत हो तो \"बदलें\" लिखें।",
    "en": "🌱 Your {crop} is probably at the \"{stage}\" stage now, so I'll check for that from "
          "today. If that's wrong, type \"change\".",
}


def _advance_stage(sub: dict, cfg, now: datetime, subscribers) -> None:
    """Move the farmer's stage on by days since sowing (D-36); tell text-channel farmers once."""
    crop = cfg.crop(sub.get("crop", "mustard"))
    had_estimate = bool(sub.get("sown_on"))
    stage, moved = refresh_stage(sub, crop, now.date())
    if not moved and had_estimate:
        return
    old = sub.get("stage")
    sub["stage"] = stage
    subscribers.update_item(
        Key={"phone": sub["phone"]},
        UpdateExpression="SET stage = :s, sown_on = :d",
        ExpressionAttributeValues={":s": stage, ":d": sub["sown_on"]})
    if not moved:
        return
    print(json.dumps({"event": "stage_advanced", "from": old, "to": stage}))
    channels = channels_for(sub)
    if not channels & {"whatsapp", "telegram"}:
        return  # phone line: no message; another missed call corrects it
    lang = sub.get("lang", "hi")
    label = crop.stage(stage).label
    names = crop.names
    if lang in ("hi", "en"):
        note = STAGE_NOTE[lang].format(crop=names[lang] if lang == "hi" else names["en"].lower(),
                                       stage=label[lang])
    else:
        try:
            note = translate(STAGE_NOTE["en"].format(crop=names["en"].lower(), stage=label["en"]), lang)
        except Exception:  # noqa: BLE001
            note = STAGE_NOTE["hi"].format(crop=names["hi"], stage=label["hi"])
    if "telegram" in channels:
        telegram.send(d360.text_body(sub["phone"], note))
    else:
        _send(sub["phone"], body=note)


def handler(event: dict | None = None, context=None) -> dict:
    event = event or {}
    scenario = event.get("scenario")
    if scenario and scenario not in SCENARIOS:
        return {"error": f"unknown scenario {scenario}"}
    load_twilio_env()
    cfg = load_config(_data_dir() / "crops.yaml")
    subscribers, alerts = _tables()
    now = datetime.now(IST)
    # The schedule runs every evening hour farmers can choose; each farmer is checked at
    # their own hour. A manual run with a scenario, or {"all": true}, checks everyone.
    hour = event.get("hour", now.hour)
    everyone = bool(scenario or event.get("all"))
    summary = {"checked": 0, "alerts": 0, "errors": 0, "hour": hour}
    for sub in subscribers.scan().get("Items", []):
        # Anyone with a saved field, crop and stage gets alerts, even half-way through a change.
        if sub.get("active") is False or not all(sub.get(k) for k in ("lat", "lon", "crop", "stage")):
            continue
        if not everyone and int(sub.get("alert_hour", 17)) != int(hour):
            continue
        if event.get("phone") and sub.get("phone") != event["phone"]:
            continue  # a manual run for one farmer (e.g. a demo replay)
        summary["checked"] += 1
        if not scenario:  # live runs only: a replay keeps the stage it was asked about
            try:
                _advance_stage(sub, cfg, now, subscribers)
            except Exception as e:  # noqa: BLE001 - never block the frost check
                print(json.dumps({"event": "stage_refresh_failed", "type": type(e).__name__}))
        try:
            rec = check_subscriber(sub, cfg, scenario, now)
        except Exception as e:  # noqa: BLE001 - one bad subscriber must not stop the rest
            summary["errors"] += 1
            print(json.dumps({"event": "subscriber_failed", "type": type(e).__name__}))
            continue
        summary["alerts"] += rec.get("level") == "alert"
        summary["errors"] += "error" in rec.get("text_result", {})
        summary["errors"] += "error" in rec.get("call_result", {})
        alerts.put_item(Item=json.loads(json.dumps(rec), parse_float=str))
    print(json.dumps({"event": "nightly_done", **summary}))
    return summary
