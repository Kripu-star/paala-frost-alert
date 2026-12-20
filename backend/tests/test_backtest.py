from datetime import date

from services.backtest import Night, grid, run, score
from services.crops import RuleParams

RULE = RuleParams(air_margin_c=4.0, max_cloud_cover_pct=30, max_wind_speed_kmh=10,
                  night_start_hour=18, night_end_hour=8)
EVENT_C = 2.0  # mustard at flowering: -2 + 4


def _n(night, forecast_min, observed, **kw):
    return Night("42123", date(2026, 1, 13), night(forecast_min, **kw), observed)


def test_score_counts_each_outcome(mustard, night):
    nights = [
        _n(night, 1.0, -0.5),             # alert, frost: hit
        _n(night, 4.0, 1.0),              # no alert, frost: miss
        _n(night, 1.5, 5.0),              # alert, no frost: false alarm
        _n(night, 8.0, 9.0),              # quiet
        _n(night, 1.0, 1.5, cloud=80),    # watch only, frost: miss
    ]
    s = score(run(nights, mustard, "flowering", RULE, EVENT_C))
    assert (s.hits, s.misses, s.false_alarms, s.quiet) == (1, 2, 1, 1)
    assert s.events == 3 and s.alerts == 2 and s.nights == 5


def test_event_threshold_is_inclusive(mustard, night):
    s = score(run([_n(night, 1.0, 2.0)], mustard, "flowering", RULE, EVENT_C))
    assert s.hits == 1


def test_nights_without_enough_forecast_are_skipped(mustard, night):
    short = Night("42123", date(2026, 1, 13), [], 0.0)
    assert run([short], mustard, "flowering", RULE, EVENT_C) == []


def test_wider_margin_and_cloud_cap_catch_more(mustard, night):
    nights = [_n(night, 3.0, 1.0), _n(night, 1.0, 1.0, cloud=45)]
    rows = {(m, c): s for m, c, s in
            grid(nights, mustard, "flowering", RULE, EVENT_C, [4.0, 5.5], [30, 50])}
    assert rows[(4.0, 30)].hits == 0
    assert rows[(5.5, 30)].hits == 1
    assert rows[(5.5, 50)].hits == 2
