"""Lambda: the public judge demo API (frontend/API.md).

POST /demo/replay   replay the Ganganagar night of 13 Jan 2026
POST /demo/reply    store the farmer's done / not done
GET  /demo/live     the same rule on tonight's forecast

Nothing here reaches a phone: every alert goes through send_message() with a
demo recipient (D-14, D-15) and is stored in DynamoDB.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.alert_view import alert_response, message_json  # noqa: E402
from services.crops import load_config  # noqa: E402
from services.forecast import fetch_live, night_window, parse_hourly  # noqa: E402
from services.frost_rule import InsufficientData, assess  # noqa: E402
from services.messages import LANGS, build_message, speech_text, whatsapp_text  # noqa: E402
from services.messenger import Recipient, send_message  # noqa: E402
from services.writer import maybe_reword  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
DEMO_PHONE = "+910000000000"
SCENARIOS = {
    "ganganagar-2026-01-13": {
        "file": "ganganagar-2026-01-13.json",
        "night_of": date(2026, 1, 13),
        "place": "Ganganagar, Rajasthan",
        "observed": {"station": "Ganganagar (Meteostat 42123)", "date": "2026-01-14",
                     "min_temp_c": -0.6},
    },
}
REPLAY_SOURCE = "Open-Meteo Previous Runs, ecmwf_ifs025, previous_day1"
LIVE_SOURCE = "Open-Meteo Forecast API (live)"


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


def _data_dir() -> Path:
    # Packaged next to the code in Lambda; repo layout locally.
    for p in (ROOT / "data", ROOT.parent / "data"):
        if (p / "crops.yaml").exists():
            return p
    raise FileNotFoundError("data/crops.yaml not found")


_CONFIG = None


def _config():
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = load_config(_data_dir() / "crops.yaml")
    return _CONFIG


def _table():
    import boto3
    return boto3.resource("dynamodb").Table(os.environ["ALERTS_TABLE"])


def _now() -> str:
    return datetime.now(IST).strftime("%Y-%m-%dT%H:%M")


def _json(status: int, body: dict) -> dict:
    return {"statusCode": status,
            "headers": {"Content-Type": "application/json",
                        "Access-Control-Allow-Origin": os.environ.get("ALLOW_ORIGIN", "*")},
            "body": json.dumps(body, ensure_ascii=False)}


def _crop_stage(params: dict):
    cfg = _config()
    try:
        crop = cfg.crop(params.get("crop") or "mustard")
        stage = params.get("stage") or "flowering"
        crop.stage(stage)
    except KeyError as e:
        raise ApiError(400, "bad_request", str(e).strip('"')) from None
    return cfg, crop, stage


def _audio_url(message) -> str | None:
    if not message or not os.environ.get("AUDIO_BUCKET"):
        return None
    try:
        from services.voice import voice_note_url
        return voice_note_url(speech_text(message), message.lang)
    except Exception as e:  # noqa: BLE001 - a missing voice note must not block the alert
        print(json.dumps({"event": "voice_failed", "reason": type(e).__name__}))
        return None


def _alert(*, place: dict, night_of: date, source: str, night, crop, stage, lang,
           observed) -> dict:
    cfg = _config()
    try:
        a = assess(night, crop, stage, cfg.rule)
    except InsufficientData as e:
        raise ApiError(422, "insufficient_data", str(e)) from None
    message = build_message(a, crop, lang)
    if message:
        message = maybe_reword(message, a.min_temp_c)
    # The voice note is always Hindi: it is what the farmer hears (D-16, D-30).
    voice = build_message(a, crop, "hi")
    alert_id = f"demo-{uuid.uuid4().hex[:12]}"
    delivery = {"channel": "demo", "status": "no_message"}
    if message:
        sent = send_message(Recipient(DEMO_PHONE, is_demo=True), body=whatsapp_text(message))
        delivery = {"channel": sent.channel, "status": sent.status}
    body = alert_response(alert_id=alert_id, place=place, night_of=night_of,
                          forecast_source=source, night=night, a=a, crop=crop, rule=cfg.rule,
                          message=message_json(message, _audio_url(voice)),
                          delivery=delivery, observed=observed)
    if os.environ.get("ALERTS_TABLE"):
        _table().put_item(Item={
            "alert_id": alert_id, "created_at": _now(), "kind": "demo",
            "place": place["name"], "night_of": night_of.isoformat(),
            "crop": crop.key, "stage": stage, "level": a.level.value,
            "min_temp_c": str(a.min_temp_c),
            "message": whatsapp_text(message) if message else "",
        })
    return body


def replay(params: dict) -> dict:
    scenario = SCENARIOS.get(params.get("scenario") or "ganganagar-2026-01-13")
    if scenario is None:
        raise ApiError(400, "bad_request", f"Unknown scenario; known: {sorted(SCENARIOS)}")
    lang = params.get("lang") or "en"
    if lang not in LANGS:
        raise ApiError(400, "bad_request", f"lang must be one of {list(LANGS)}")
    cfg, crop, stage = _crop_stage(params)
    raw = json.loads((_data_dir() / "scenarios" / scenario["file"]).read_text(encoding="utf-8"))
    night = night_window(parse_hourly(raw, "_previous_day1"), scenario["night_of"],
                         cfg.rule.night_start_hour, cfg.rule.night_end_hour)
    return _alert(place={"name": scenario["place"], "lat": raw["latitude"], "lon": raw["longitude"]},
                  night_of=scenario["night_of"], source=REPLAY_SOURCE, night=night, crop=crop,
                  stage=stage, lang=lang, observed=scenario["observed"])


def live(params: dict) -> dict:
    try:
        lat, lon = float(params["lat"]), float(params["lon"])
    except (KeyError, TypeError, ValueError):
        raise ApiError(400, "bad_request", "lat and lon are required numbers") from None
    if not (6 <= lat <= 38 and 68 <= lon <= 98):
        raise ApiError(400, "bad_request", "lat/lon must be inside India")
    lang = params.get("lang") or "en"
    if lang not in LANGS:
        raise ApiError(400, "bad_request", f"lang must be one of {list(LANGS)}")
    cfg, crop, stage = _crop_stage(params)
    now = datetime.now(IST)
    # Before the night ends (08:00) the night in progress started yesterday.
    night_of = now.date() - timedelta(days=1) if now.hour < cfg.rule.night_end_hour else now.date()
    try:
        raw = fetch_live(lat, lon, forecast_days=2)
    except Exception as e:  # noqa: BLE001
        raise ApiError(502, "forecast_unavailable", f"Open-Meteo did not respond ({type(e).__name__})") from None
    night = night_window(parse_hourly(raw), night_of, cfg.rule.night_start_hour,
                         cfg.rule.night_end_hour)
    name = params.get("place") or f"{lat:.2f}, {lon:.2f}"
    return _alert(place={"name": name, "lat": raw.get("latitude", lat), "lon": raw.get("longitude", lon)},
                  night_of=night_of, source=LIVE_SOURCE, night=night, crop=crop, stage=stage,
                  lang=lang, observed=None)


def reply(params: dict) -> dict:
    alert_id, choice = params.get("alert_id"), params.get("reply")
    if not (isinstance(alert_id, str) and alert_id.startswith("demo-") and len(alert_id) <= 40):
        raise ApiError(400, "bad_request", "alert_id is required")
    if choice not in ("done", "not_done"):
        raise ApiError(400, "bad_request", "reply must be done or not_done")
    saved_at = _now()
    if os.environ.get("ALERTS_TABLE"):
        from botocore.exceptions import ClientError
        try:
            _table().update_item(
                Key={"alert_id": alert_id},
                UpdateExpression="SET reply = :r, replied_at = :t",
                ConditionExpression="attribute_exists(alert_id)",
                ExpressionAttributeValues={":r": choice, ":t": saved_at})
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(404, "bad_request", "Unknown alert_id") from None
            raise
    return {"alert_id": alert_id, "reply": choice, "saved_at": saved_at}


ROUTES = {("POST", "/demo/replay"): replay, ("POST", "/demo/reply"): reply,
          ("GET", "/demo/live"): live}


def handler(event: dict, context=None) -> dict:
    http = (event.get("requestContext") or {}).get("http") or {}
    method = http.get("method") or event.get("httpMethod", "")
    path = event.get("rawPath") or event.get("path", "")
    route = ROUTES.get((method, path))
    if route is None:
        return _json(404, {"error": "bad_request", "detail": f"No route {method} {path}"})
    try:
        if method == "GET":
            params = event.get("queryStringParameters") or {}
        else:
            raw = event.get("body") or "{}"
            if event.get("isBase64Encoded"):
                raw = base64.b64decode(raw).decode("utf-8")
            params = json.loads(raw)
            if not isinstance(params, dict):
                raise ValueError
    except (ValueError, UnicodeDecodeError):
        return _json(400, {"error": "bad_request", "detail": "Body must be a JSON object"})
    try:
        return _json(200, route(params))
    except ApiError as e:
        return _json(e.status, {"error": e.code, "detail": e.detail})
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"event": "internal_error", "type": type(e).__name__, "detail": str(e)[:300]}))
        return _json(500, {"error": "internal", "detail": "Something went wrong"})
