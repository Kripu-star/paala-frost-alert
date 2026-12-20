"""Export the real frost rule output for the Ganganagar replay as the frontend mock.

Run from the repo root: .venv/bin/python frontend/scripts/export_mock.py
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services.crops import load_config  # noqa: E402
from services.forecast import night_window, parse_hourly  # noqa: E402
from services.frost_rule import Level, assess, why_line  # noqa: E402

FIXTURE = ROOT / "backend/tests/fixtures/ganganagar_2026-01-13_previous_day1.json"
OUT = ROOT / "frontend/src/api/mock/ganganagar-2026-01-13.json"
NIGHT = date(2026, 1, 13)
OBSERVED = {"station": "Ganganagar (Meteostat 42123)", "date": "2026-01-14", "min_temp_c": -0.6}


def t(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


def main() -> None:
    cfg = load_config()
    crop, rule = cfg.crop("mustard"), cfg.rule
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    night = night_window(parse_hourly(raw, "_previous_day1"), NIGHT,
                         rule.night_start_hour, rule.night_end_hour)
    hourly = [{"time": t(p.time), "temp_c": p.temp_c, "dew_point_c": p.dew_point_c,
               "cloud_pct": p.cloud_pct, "wind_kmh": p.wind_kmh} for p in night]

    stages = {}
    for key, stage in crop.stages.items():
        a = assess(night, crop, key, rule)
        message = None
        if a.level is Level.ALERT:
            message = {
                "text": f"Frost risk tonight for your {crop.names['en'].lower()} "
                        f"({stage.label['en'].lower()}). Act this evening.",
                "actions": [{"id": x.id, "text": x.text["en"], "source": x.source,
                             "verbatim": x.verbatim,
                             **({"safety": x.safety["en"]} if x.safety else {})}
                            for x in crop.enabled_actions()],
                "audio_url": None,
                "generated_by": "config",
            }
        stages[key] = {
            "alert_id": f"demo-ganganagar-2026-01-13-{key}",
            "place": {"name": "Ganganagar, Rajasthan",
                      "lat": raw["latitude"], "lon": raw["longitude"]},
            "night_of": NIGHT.isoformat(),
            "forecast_source": "Open-Meteo Previous Runs, ecmwf_ifs025, previous_day1",
            "hourly": hourly,
            "assessment": {
                "level": a.level.value, "trigger": a.trigger.value if a.trigger else None,
                "crop": a.crop, "stage": a.stage, "stage_label": stage.label["en"],
                "min_temp_c": a.min_temp_c, "min_temp_time": t(a.min_temp_time),
                "mean_cloud_pct": a.mean_cloud_pct, "mean_wind_kmh": a.mean_wind_kmh,
                "min_dew_point_c": a.min_dew_point_c, "critical_c": a.critical_c,
                "trigger_c": a.trigger_c, "clear_sky": a.clear_sky, "calm": a.calm,
            },
            "why": why_line(a, crop),
            "message": message,
            "delivery": {"channel": "demo", "status": "demo"},
            "observed": OBSERVED,
        }
    rules = {"max_cloud_cover_pct": rule.max_cloud_cover_pct,
             "max_wind_speed_kmh": rule.max_wind_speed_kmh, "air_margin_c": rule.air_margin_c}
    OUT.write_text(json.dumps({"rule": rules, "stages": stages}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: " +
          ", ".join(f"{k}={v['assessment']['level']}" for k, v in stages.items()))


if __name__ == "__main__":
    main()
