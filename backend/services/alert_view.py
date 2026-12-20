"""The demo API's alert response (frontend/API.md), built in one place so the
Lambda and the frontend mock (frontend/scripts/export_mock.py) stay identical."""

from __future__ import annotations

from datetime import date

from .crops import Crop, RuleParams
from .forecast import HourlyPoint
from .frost_rule import Assessment, why_line
from .messages import AlertMessage


def _t(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


def message_json(m: AlertMessage | None, audio_url: str | None = None) -> dict | None:
    if m is None:
        return None
    return {
        "text": m.text,
        "lang": m.lang,
        "actions": [{"id": a.id, "text": a.text, "source": a.source, "verbatim": a.verbatim,
                     **({"safety": a.safety} if a.safety else {})} for a in m.actions],
        "audio_url": audio_url,
        "audio_lang": "hi" if audio_url else None,
        "generated_by": m.generated_by,
    }


def alert_response(*, alert_id: str, place: dict, night_of: date, forecast_source: str,
                   night: list[HourlyPoint], a: Assessment, crop: Crop, rule: RuleParams,
                   message: dict | None, delivery: dict, observed: dict | None) -> dict:
    stage = crop.stage(a.stage)
    return {
        "alert_id": alert_id,
        "place": place,
        "night_of": night_of.isoformat(),
        "forecast_source": forecast_source,
        "hourly": [{"time": _t(p.time), "temp_c": p.temp_c, "dew_point_c": p.dew_point_c,
                    "cloud_pct": p.cloud_pct, "wind_kmh": p.wind_kmh} for p in night],
        "assessment": {
            "level": a.level.value, "trigger": a.trigger.value if a.trigger else None,
            "crop": a.crop, "stage": a.stage, "stage_label": stage.label["en"],
            "min_temp_c": a.min_temp_c, "min_temp_time": _t(a.min_temp_time),
            "mean_cloud_pct": a.mean_cloud_pct, "mean_wind_kmh": a.mean_wind_kmh,
            "min_dew_point_c": a.min_dew_point_c, "critical_c": a.critical_c,
            "trigger_c": a.trigger_c, "clear_sky": a.clear_sky, "calm": a.calm,
        },
        "why": why_line(a, crop),
        "message": message,
        "delivery": delivery,
        "observed": observed,
        "rule": {"max_cloud_cover_pct": rule.max_cloud_cover_pct,
                 "max_wind_speed_kmh": rule.max_wind_speed_kmh,
                 "air_margin_c": rule.air_margin_c},
    }
