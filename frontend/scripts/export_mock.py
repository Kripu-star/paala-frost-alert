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

from services.alert_view import alert_response, message_json  # noqa: E402
from services.crops import load_config  # noqa: E402
from services.forecast import night_window, parse_hourly  # noqa: E402
from services.frost_rule import assess  # noqa: E402
from services.messages import build_message  # noqa: E402

FIXTURE = ROOT / "data/scenarios/ganganagar-2026-01-13.json"
OUT = ROOT / "frontend/src/api/mock/ganganagar-2026-01-13.json"
NIGHT = date(2026, 1, 13)
OBSERVED = {"station": "Ganganagar (Meteostat 42123)", "date": "2026-01-14", "min_temp_c": -0.6}
SOURCE = "Open-Meteo Previous Runs, ecmwf_ifs025, previous_day1"


def main() -> None:
    cfg = load_config()
    crop, rule = cfg.crop("mustard"), cfg.rule
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    night = night_window(parse_hourly(raw, "_previous_day1"), NIGHT,
                         rule.night_start_hour, rule.night_end_hour)
    place = {"name": "Ganganagar, Rajasthan", "lat": raw["latitude"], "lon": raw["longitude"]}

    langs = {}
    for lang in ("en", "hi"):
        stages = {}
        for key in crop.stages:
            a = assess(night, crop, key, rule)
            m = build_message(a, crop, lang)
            body = alert_response(
                alert_id=f"demo-ganganagar-2026-01-13-{key}-{lang}", place=place, night_of=NIGHT,
                forecast_source=SOURCE, night=night, a=a, crop=crop, rule=rule,
                message=message_json(m), observed=OBSERVED,
                delivery={"channel": "demo", "status": "demo" if m else "no_message"})
            body.pop("rule")
            stages[key] = body
        langs[lang] = {"stages": stages}
    rules = {"max_cloud_cover_pct": rule.max_cloud_cover_pct,
             "max_wind_speed_kmh": rule.max_wind_speed_kmh, "air_margin_c": rule.air_margin_c}
    OUT.write_text(json.dumps({"rule": rules, "langs": langs}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: " +
          ", ".join(f"{k}={v['assessment']['level']}" for k, v in langs["en"]["stages"].items()))


if __name__ == "__main__":
    main()
