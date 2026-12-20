"""Backtest the frost rule: what the forecast said a day ahead vs what the
weather station recorded (docs/DECISIONS.md D-07, D-09, D-29).

A night "had frost risk" when the station's minimum was at or below the event
threshold. The rule "caught" it when it raised an ALERT from the day-ahead
forecast. WATCH counts as no alert, because no message is sent.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

from .crops import Crop, RuleParams
from .forecast import HourlyPoint
from .frost_rule import Assessment, InsufficientData, assess


@dataclass(frozen=True)
class Night:
    station: str
    night_of: date
    points: list[HourlyPoint]
    observed_min_c: float


@dataclass(frozen=True)
class Outcome:
    night: Night
    assessment: Assessment
    event: bool

    @property
    def alerted(self) -> bool:
        return self.assessment.should_alert


@dataclass(frozen=True)
class Score:
    hits: int
    misses: int
    false_alarms: int
    quiet: int

    @property
    def events(self) -> int:
        return self.hits + self.misses

    @property
    def alerts(self) -> int:
        return self.hits + self.false_alarms

    @property
    def nights(self) -> int:
        return self.hits + self.misses + self.false_alarms + self.quiet


def run(nights: list[Night], crop: Crop, stage: str, rule: RuleParams,
        event_c: float) -> list[Outcome]:
    """Assess every night; nights with too few forecast hours are skipped."""
    out = []
    for n in nights:
        try:
            a = assess(n.points, crop, stage, rule)
        except InsufficientData:
            continue
        out.append(Outcome(n, a, n.observed_min_c <= event_c))
    return out


def score(outcomes: list[Outcome]) -> Score:
    hits = sum(o.alerted and o.event for o in outcomes)
    misses = sum(o.event and not o.alerted for o in outcomes)
    false_alarms = sum(o.alerted and not o.event for o in outcomes)
    return Score(hits, misses, false_alarms, len(outcomes) - hits - misses - false_alarms)


def grid(nights: list[Night], crop: Crop, stage: str, rule: RuleParams, event_c: float,
         margins: list[float], cloud_caps: list[float]) -> list[tuple[float, float, Score]]:
    """Score every (margin, cloud cap) pair, keeping the other rule settings."""
    rows = []
    for m in margins:
        for c in cloud_caps:
            r = replace(rule, air_margin_c=m, max_cloud_cover_pct=c)
            rows.append((m, c, score(run(nights, crop, stage, r, event_c))))
    return rows
