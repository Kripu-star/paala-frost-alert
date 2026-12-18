import pytest

from services.crops import load_config


def test_mustard_thresholds_match_fao_table(mustard):
    # FAO Table 4.5, white mustard (D-23).
    assert (mustard.stage("vegetative").tc_warm, mustard.stage("vegetative").tc_cold) == (-4.0, -6.0)
    assert (mustard.stage("flowering").tc_warm, mustard.stage("flowering").tc_cold) == (-2.0, -3.0)
    assert (mustard.stage("pod").tc_warm, mustard.stage("pod").tc_cold) == (-3.0, -4.0)


def test_every_cited_source_exists(config):
    for crop in config.crops.values():
        assert crop.threshold_source in config.sources
        for action in crop.actions:
            assert action.source in config.sources


def test_spray_action_is_verbatim_with_safety_line(mustard):
    spray = next(a for a in mustard.enabled_actions() if a.id == "mustard_spray")
    assert spray.verbatim
    assert "500 ppm" in spray.text["en"] and "0.1%" in spray.text["en"]
    assert spray.safety and "never water to acid" in spray.safety["en"]


def test_irrigation_is_the_first_action(mustard):
    assert mustard.enabled_actions()[0].id == "evening_light_irrigation"


def test_unknown_stage_and_crop_raise(config, mustard):
    with pytest.raises(KeyError):
        mustard.stage("harvest")
    with pytest.raises(KeyError):
        config.crop("wheat")


def test_missing_source_is_rejected(tmp_path):
    bad = tmp_path / "crops.yaml"
    bad.write_text("""
sources: {}
rule: {air_margin_c: 4, max_cloud_cover_pct: 30, max_wind_speed_kmh: 10, night_start_hour: 18, night_end_hour: 8}
crops:
  x:
    names: {en: X}
    threshold_source: nowhere
    stages: {s: {label: {en: S}, tc_warm: -1, tc_cold: -2}}
""", encoding="utf-8")
    with pytest.raises(ValueError, match="sources not defined"):
        load_config(bad)
