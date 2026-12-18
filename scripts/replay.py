"""Replay one past night: what the forecast said a day ahead, what the rule
decided, and what the weather station then recorded.

Usage (from the repo root):
    .venv/bin/python scripts/replay.py
    .venv/bin/python scripts/replay.py --lat 29.92 --lon 73.92 --night 2026-01-13 \
        --station 42123 --stage flowering
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from services.crops import load_config  # noqa: E402
from services.forecast import USER_AGENT, fetch_previous_day, night_window, parse_hourly  # noqa: E402
from services.frost_rule import assess, why_line  # noqa: E402

METEOSTAT_DAILY = "https://bulk.meteostat.net/v2/daily/{station}.csv.gz"


def station_min(station: str, day: date) -> float | None:
    """Daily minimum temperature (°C) from a Meteostat bulk file, or None."""
    req = urllib.request.Request(METEOSTAT_DAILY.format(station=station),
                                 headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        text = gzip.decompress(resp.read()).decode("utf-8")
    for row in csv.reader(io.StringIO(text)):
        if row and row[0] == day.isoformat():
            return float(row[2]) if row[2] else None
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lat", type=float, default=29.92)
    ap.add_argument("--lon", type=float, default=73.92)
    ap.add_argument("--night", type=date.fromisoformat, default=date(2026, 1, 13),
                    help="date the night starts (evening), YYYY-MM-DD")
    ap.add_argument("--station", default="42123", help="Meteostat station id (default: Ganganagar)")
    ap.add_argument("--crop", default="mustard")
    ap.add_argument("--stage", default="flowering")
    args = ap.parse_args()

    config = load_config()
    crop = config.crop(args.crop)
    payload = fetch_previous_day(args.lat, args.lon, args.night)
    window = night_window(parse_hourly(payload, "_previous_day1"), args.night,
                          config.rule.night_start_hour, config.rule.night_end_hour)
    a = assess(window, crop, args.stage, config.rule)

    print(f"Night of {args.night} at ({args.lat}, {args.lon}), {crop.key} at {args.stage}")
    print(f"  Decision: {a.level.value.upper()}" + (f" ({a.trigger.value})" if a.trigger else ""))
    print(f"  Why: {why_line(a, crop)}")
    observed = station_min(args.station, args.night + timedelta(days=1))
    if observed is None:
        print(f"  Station {args.station}: no reading for {args.night + timedelta(days=1)}")
    else:
        print(f"  Station {args.station} recorded a minimum of {observed:.1f} °C "
              f"on {args.night + timedelta(days=1)}")


if __name__ == "__main__":
    main()
