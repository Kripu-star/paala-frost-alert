from datetime import date, datetime

import pytest

from services.crops import RuleParams
from services.forecast import HourlyPoint, night_window, parse_hourly
from services.frost_rule import InsufficientData, Level, Trigger, assess, why_line


# --- rule logic on synthetic nights (flowering: critical -2.0, trigger 2.0) ---
# Fixed parameters, so these tests check the logic, not the tuned values in
# data/crops.yaml (those are checked by the backtest and the replay below).
RULE = RuleParams(air_margin_c=4.0, max_cloud_cover_pct=30, max_wind_speed_kmh=10,
                  night_start_hour=18, night_end_hour=8)

def test_clear_calm_night_below_trigger_alerts(config, mustard, night):
    a = assess(night(1.5, cloud=10, wind=3), mustard, "flowering", RULE)
    assert a.level is Level.ALERT and a.trigger is Trigger.RADIATION
    assert a.trigger_c == 2.0


def test_trigger_is_inclusive(config, mustard, night):
    a = assess(night(2.0), mustard, "flowering", RULE)
    assert a.level is Level.ALERT


def test_just_above_trigger_is_no_alert(config, mustard, night):
    a = assess(night(2.1), mustard, "flowering", RULE)
    assert a.level is Level.NONE


def test_cloudy_night_below_trigger_is_watch(config, mustard, night):
    a = assess(night(1.0, cloud=80), mustard, "flowering", RULE)
    assert a.level is Level.WATCH and not a.should_alert


def test_windy_night_below_trigger_is_watch(config, mustard, night):
    a = assess(night(1.0, wind=20), mustard, "flowering", RULE)
    assert a.level is Level.WATCH


def test_air_at_critical_alerts_even_when_cloudy_and_windy(config, mustard, night):
    a = assess(night(-2.0, cloud=90, wind=25), mustard, "flowering", RULE)
    assert a.level is Level.ALERT and a.trigger is Trigger.DIRECT


def test_hardier_stage_needs_colder_night(config, mustard, night):
    n = night(1.0)
    # flowering trigger: -2 + 4 = 2.0, so 1.0 alerts
    assert assess(n, mustard, "flowering", RULE).level is Level.ALERT
    # vegetative trigger: -4 + 4 = 0.0, so 1.0 does not
    assert assess(n, mustard, "vegetative", RULE).level is Level.NONE


def test_coldest_hour_is_reported(config, mustard, night):
    a = assess(night(1.5), mustard, "flowering", RULE)
    assert a.min_temp_time == datetime(2026, 1, 14, 7)


def test_missing_hours_are_skipped(config, mustard, night):
    n = night(1.5)
    n[3] = HourlyPoint(n[3].time, None, None, None, None)
    assert assess(n, mustard, "flowering", RULE).hours_used == 14


def test_mostly_empty_night_raises(config, mustard, night):
    n = [HourlyPoint(p.time, None, None, None, None) for p in night(1.0)]
    with pytest.raises(InsufficientData):
        assess(n, mustard, "flowering", RULE)


# --- why-this-alert line ---

def test_why_line_for_radiation_alert(config, mustard, night):
    a = assess(night(1.5), mustard, "flowering", RULE)
    line = why_line(a, mustard)
    assert "Forecast minimum 1.5 °C around 07:00" in line
    assert "Mustard at flowering is damaged from \u22122.0 °C" in line
    assert "warns at 2.0 °C or below" in line


def test_why_line_for_watch_names_the_reason(config, mustard, night):
    a = assess(night(1.0, cloud=80), mustard, "flowering", RULE)
    assert "cloudy" in why_line(a, mustard) and "No alert sent" in why_line(a, mustard)


# --- real replay: Ganganagar, forecast for the night of 13-14 Jan 2026 ---
# The IMD station (Meteostat 42123) recorded a minimum of -0.6 °C on 14 Jan 2026.

def test_ganganagar_replay_alerts_for_flowering_mustard(config, mustard, load_fixture):
    points = parse_hourly(load_fixture("ganganagar_2026-01-13_previous_day1.json"), "_previous_day1")
    window = night_window(points, date(2026, 1, 13), config.rule.night_start_hour,
                          config.rule.night_end_hour)
    assert len(window) == 15
    a = assess(window, mustard, "flowering", config.rule)
    assert a.level is Level.ALERT and a.trigger is Trigger.RADIATION
    assert a.min_temp_c == pytest.approx(1.6, abs=0.05)
    assert a.clear_sky and a.calm


def test_night_window_bounds():
    pts = [HourlyPoint(datetime(2026, 1, 13, h), 5, 0, 0, 0) for h in range(24)] + \
          [HourlyPoint(datetime(2026, 1, 14, h), 5, 0, 0, 0) for h in range(24)]
    w = night_window(pts, date(2026, 1, 13), 18, 8)
    assert w[0].time == datetime(2026, 1, 13, 18) and w[-1].time == datetime(2026, 1, 14, 8)


def test_parse_hourly_rejects_error_payload():
    with pytest.raises(ValueError, match="Open-Meteo error"):
        parse_hourly({"error": True, "reason": "bad"})
