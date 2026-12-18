"""The frost decision. Deterministic code; the AI never decides (D-02).

For one night and one crop stage:

- ALERT (direct): the forecast 2 m air minimum is at or below the stage's
  critical temperature. The air itself is cold enough to damage the crop,
  whatever the sky.
- ALERT (radiation): the minimum is at or below the trigger (critical
  temperature + safety margin) on a clear, calm night. Flowers and pods under
  a clear sky run colder than the air (FAO), so the margin covers that gap.
- WATCH: the minimum is at or below the trigger, but the night is cloudy or
  windy, so a radiation frost is less likely. No message is sent.
- NONE: no frost risk for this stage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from statistics import fmean

from .crops import Crop, RuleParams
from .forecast import HourlyPoint

MIN_VALID_FRACTION = 0.5


class Level(str, Enum):
    ALERT = "alert"
    WATCH = "watch"
    NONE = "none"


class Trigger(str, Enum):
    DIRECT = "direct"
    RADIATION = "radiation"


class InsufficientData(ValueError):
    """Too few forecast hours with values to judge the night."""


@dataclass(frozen=True)
class Assessment:
    level: Level
    trigger: Trigger | None
    crop: str
    stage: str
    min_temp_c: float
    min_temp_time: datetime
    mean_cloud_pct: float
    mean_wind_kmh: float
    min_dew_point_c: float | None
    critical_c: float
    trigger_c: float
    clear_sky: bool
    calm: bool
    hours_used: int

    @property
    def should_alert(self) -> bool:
        return self.level is Level.ALERT


def _values(points: list[HourlyPoint], attr: str) -> list[float]:
    return [getattr(p, attr) for p in points if getattr(p, attr) is not None]


def assess(night: list[HourlyPoint], crop: Crop, stage_key: str,
           rule: RuleParams) -> Assessment:
    stage = crop.stage(stage_key)
    temps = [p for p in night if p.temp_c is not None]
    clouds = _values(night, "cloud_pct")
    winds = _values(night, "wind_kmh")
    dews = _values(night, "dew_point_c")

    needed = max(1, int(len(night) * MIN_VALID_FRACTION)) if night else 1
    if len(temps) < needed or len(clouds) < needed or len(winds) < needed:
        raise InsufficientData(
            f"Only {len(temps)} temperature, {len(clouds)} cloud and {len(winds)} wind "
            f"values in a {len(night)}-hour night")

    coldest = min(temps, key=lambda p: p.temp_c)
    min_temp = coldest.temp_c
    mean_cloud = fmean(clouds)
    mean_wind = fmean(winds)
    critical = stage.tc_warm
    trigger_c = critical + rule.air_margin_c
    clear = mean_cloud <= rule.max_cloud_cover_pct
    calm = mean_wind <= rule.max_wind_speed_kmh

    if min_temp <= critical:
        level, trigger = Level.ALERT, Trigger.DIRECT
    elif min_temp <= trigger_c and clear and calm:
        level, trigger = Level.ALERT, Trigger.RADIATION
    elif min_temp <= trigger_c:
        level, trigger = Level.WATCH, None
    else:
        level, trigger = Level.NONE, None

    return Assessment(
        level=level, trigger=trigger, crop=crop.key, stage=stage.key,
        min_temp_c=min_temp, min_temp_time=coldest.time,
        mean_cloud_pct=round(mean_cloud, 1), mean_wind_kmh=round(mean_wind, 1),
        min_dew_point_c=min(dews) if dews else None,
        critical_c=critical, trigger_c=trigger_c,
        clear_sky=clear, calm=calm, hours_used=len(temps),
    )


def _fmt_c(value: float) -> str:
    return f"{value:.1f}".replace("-", "\u2212") + " \u00b0C"


def why_line(a: Assessment, crop: Crop) -> str:
    """One-line English explanation of what triggered (or didn't trigger) the alert."""
    stage = crop.stage(a.stage)
    crop_name = crop.names.get("en", crop.key).lower()
    stage_name = stage.label.get("en", stage.key).lower()
    facts = (f"Forecast minimum {_fmt_c(a.min_temp_c)} around {a.min_temp_time:%H:%M}, "
             f"cloud {a.mean_cloud_pct:.0f}%, wind {a.mean_wind_kmh:.1f} km/h.")
    threshold = (f"{crop_name.capitalize()} at {stage_name} is damaged from "
                 f"{_fmt_c(a.critical_c)}")
    if a.trigger is Trigger.DIRECT:
        return f"{facts} {threshold}, and the air itself is forecast to reach that."
    if a.trigger is Trigger.RADIATION:
        return (f"{facts} {threshold}; on a clear, calm night the crop runs colder than "
                f"the air, so Paala warns at {_fmt_c(a.trigger_c)} or below.")
    if a.level is Level.WATCH:
        reasons = [r for r, bad in (("cloudy", not a.clear_sky), ("windy", not a.calm)) if bad]
        return (f"{facts} Close to the {_fmt_c(a.trigger_c)} warning level, but the night is "
                f"{' and '.join(reasons)}, so frost is less likely. No alert sent.")
    return f"{facts} Above the {_fmt_c(a.trigger_c)} warning level for {crop_name} at {stage_name}. No alert."
