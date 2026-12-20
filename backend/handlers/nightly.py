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
from services.messages import BUTTONS, build_message, speech_text, whatsapp_text  # noqa: E402
from services.messenger import MessengerError, Recipient, send_message  # noqa: E402
from services import d360  # noqa: E402
from services.secrets import load_twilio_env  # noqa: E402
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
        # 63016: outside the 24-hour window; only an approved template may be sent.
        sid = os.environ.get("TWILIO_ALERT_CONTENT_SID")
        if "63016" in str(e) and sid and body:
            r = send_message(Recipient(phone, is_demo=False), content_sid=sid)
            return {"sid": r.message_sid, "status": r.status, "template": True}
        return {"error": str(e)[:200]}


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
            return text, buttons, build_message(a, crop, "hi")
        except Exception as e:  # noqa: BLE001 - fall back to Hindi
            print(json.dumps({"event": "translation_fallback", "lang": lang, "type": type(e).__name__}))
            lang = "hi"
    m = maybe_reword(build_message(a, crop, lang), a.min_temp_c)
    text = whatsapp_text(m, buttons=use_buttons)
    if scenario:
        text = REPLAY_NOTE[lang] + "\n\n" + text
    return text, BUTTONS[lang], m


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
    record = {"alert_id": f"{'replay' if scenario else 'live'}-{night_of}-{sub['phone'][-4:]}-{now:%H%M%S}",
              "created_at": now.strftime("%Y-%m-%dT%H:%M"), "kind": "replay" if scenario else "live",
              "phone": sub["phone"], "place": sub.get("place", ""), "night_of": night_of.isoformat(),
              "crop": crop.key, "stage": stage}
    try:
        a = assess(night, crop, stage, cfg.rule)
    except InsufficientData as e:
        return {**record, "level": "unknown", "error": str(e)[:200]}
    record.update(level=a.level.value, min_temp_c=str(a.min_temp_c))
    if a.level is not Level.ALERT:
        return record
    use_buttons = bool(os.environ.get("D360_API_KEY"))
    text, buttons, m = _render(a, crop, lang, use_buttons, scenario)
    record["message"] = text
    record["text_result"] = _send(sub["phone"], body=text, buttons=buttons if use_buttons else None)
    if os.environ.get("AUDIO_BUCKET") and "error" not in record["text_result"]:
        try:
            from services.voice import voice_note_url
            record["voice_result"] = _send(sub["phone"], media_url=voice_note_url(speech_text(m), lang))
        except Exception as e:  # noqa: BLE001 - the text alert already went out
            record["voice_result"] = {"error": type(e).__name__}
    return record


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
        try:
            rec = check_subscriber(sub, cfg, scenario, now)
        except Exception as e:  # noqa: BLE001 - one bad subscriber must not stop the rest
            summary["errors"] += 1
            print(json.dumps({"event": "subscriber_failed", "type": type(e).__name__}))
            continue
        summary["alerts"] += rec.get("level") == "alert"
        summary["errors"] += "error" in rec.get("text_result", {})
        alerts.put_item(Item=json.loads(json.dumps(rec), parse_float=str))
    print(json.dumps({"event": "nightly_done", **summary}))
    return summary
