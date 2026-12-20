"""Fetch hourly forecasts from Open-Meteo and cut out one night.

Two sources:
- live: the Forecast API, for tonight's alert.
- previous day: the Previous Runs API (`*_previous_day1` variables, model
  ecmwf_ifs025), i.e. what the forecast said about a past night one day ahead.
  Used for the replay and the backtest (docs/DECISIONS.md D-07).

Times are local (Asia/Kolkata) and naive.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
TIMEZONE = "Asia/Kolkata"
REPLAY_MODEL = "ecmwf_ifs025"
VARIABLES = ("temperature_2m", "dew_point_2m", "cloud_cover", "wind_speed_10m")
USER_AGENT = "paala-frost-alert/0.1"


@dataclass(frozen=True)
class HourlyPoint:
    time: datetime
    temp_c: float | None
    dew_point_c: float | None
    cloud_pct: float | None
    wind_kmh: float | None


def parse_hourly(payload: dict, suffix: str = "") -> list[HourlyPoint]:
    """Turn an Open-Meteo JSON response into HourlyPoints.

    `suffix` is "_previous_day1" for Previous Runs responses.
    """
    if payload.get("error"):
        raise ValueError(f"Open-Meteo error: {payload.get('reason')}")
    h = payload["hourly"]
    cols = [h.get(v + suffix) for v in VARIABLES]
    missing = [v + suffix for v, col in zip(VARIABLES, cols) if col is None]
    if missing:
        raise ValueError(f"Open-Meteo response is missing {missing}")
    return [
        HourlyPoint(datetime.fromisoformat(t), *(col[i] for col in cols))
        for i, t in enumerate(h["time"])
    ]


def night_window(points: list[HourlyPoint], night_of: date,
                 start_hour: int, end_hour: int) -> list[HourlyPoint]:
    """Hours from start_hour on `night_of` to end_hour the next morning, inclusive."""
    start = datetime.combine(night_of, datetime.min.time()).replace(hour=start_hour)
    end = datetime.combine(night_of + timedelta(days=1), datetime.min.time()).replace(hour=end_hour)
    return [p for p in points if start <= p.time <= end]


def _get_json(url: str, params: dict, timeout: float = 15.0) -> dict:
    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(f"{url}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def fetch_live(lat: float, lon: float, forecast_days: int = 2) -> dict:
    """Raw Forecast API response for the next `forecast_days` days."""
    return _get_json(FORECAST_URL, {
        "latitude": lat, "longitude": lon,
        "hourly": ",".join(VARIABLES),
        "timezone": TIMEZONE,
        "forecast_days": forecast_days,
    })


def fetch_previous_day(lat: float, lon: float, night_of: date) -> dict:
    """Raw Previous Runs response covering the night starting on `night_of`."""
    return fetch_previous_day_range(lat, lon, night_of, night_of + timedelta(days=1))


def fetch_previous_day_range(lat: float, lon: float, start: date, end: date) -> dict:
    """Raw Previous Runs response (forecast made a day ahead) for start..end inclusive."""
    return _get_json(PREVIOUS_RUNS_URL, {
        "latitude": lat, "longitude": lon,
        "hourly": ",".join(v + "_previous_day1" for v in VARIABLES),
        "models": REPLAY_MODEL,
        "timezone": TIMEZONE,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }, timeout=60.0)
