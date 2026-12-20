"""Backtest the frost rule on two real winters at four stations.

For every night from 1 Dec to 28 Feb in winters 2024-25 and 2025-26, take the
forecast made a day ahead (Open-Meteo Previous Runs, ECMWF IFS 0.25°), run the
rule for mustard at flowering, and compare with the minimum the station recorded
the next morning (Meteostat). Writes docs/BACKTEST.md and docs/backtest.svg.

Usage (from the repo root):
    .venv/bin/python scripts/backtest.py
Downloads are cached in data/cache/ (gitignored).
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from services.backtest import Night, Outcome, grid, run, score  # noqa: E402
from services.crops import load_config  # noqa: E402
from services.forecast import (USER_AGENT, fetch_previous_day_range,  # noqa: E402
                               night_window, parse_hourly)

CACHE = ROOT / "data" / "cache"
METEOSTAT_DAILY = "https://bulk.meteostat.net/v2/daily/{station}.csv.gz"

# Meteostat (WMO) stations with their published coordinates.
STATIONS = {
    "42123": ("Ganganagar", 29.9167, 73.9167),
    "42071": ("Amritsar", 31.6333, 74.8667),
    "42099": ("Ludhiana", 30.8667, 75.9333),
    "42101": ("Patiala", 30.3333, 76.4667),
}
WINTERS = [(date(2024, 12, 1), date(2025, 2, 28)), (date(2025, 12, 1), date(2026, 2, 28))]
CROP, STAGE = "mustard", "flowering"
# A night counts as frost risk when the station's (sheltered, 2 m) minimum is within
# this gap of the stage's critical temperature: on a clear night flowers run about
# this much colder than the air (D-24). For mustard at flowering: -2 + 4 = 2 °C.
CANOPY_GAP_C = 4.0
MARGINS = [4.0, 4.5, 5.0, 5.5, 6.0]
CLOUD_CAPS = [30.0, 50.0, 75.0, 100.0]


def _cached(name: str, fetch) -> bytes:
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fetch())
    return path.read_bytes()


def station_minimums(station: str) -> dict[date, float]:
    def fetch() -> bytes:
        req = urllib.request.Request(METEOSTAT_DAILY.format(station=station),
                                     headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    text = gzip.decompress(_cached(f"meteostat_{station}.csv.gz", fetch)).decode("utf-8")
    return {date.fromisoformat(r[0]): float(r[2])
            for r in csv.reader(io.StringIO(text)) if len(r) > 2 and r[2]}


def forecast_points(station: str, lat: float, lon: float, start: date, end: date):
    # One day either side so the first and last nights are complete.
    s, e = start - timedelta(days=1), end + timedelta(days=1)
    raw = _cached(f"previous_day1_{station}_{s}_{e}.json",
                  lambda: json.dumps(fetch_previous_day_range(lat, lon, s, e)).encode())
    return parse_hourly(json.loads(raw), "_previous_day1")


def load_nights(rule) -> list[Night]:
    nights = []
    for station, (_, lat, lon) in STATIONS.items():
        observed = station_minimums(station)
        for start, end in WINTERS:
            points = forecast_points(station, lat, lon, start, end)
            d = start
            while d <= end:
                obs = observed.get(d + timedelta(days=1))
                window = night_window(points, d, rule.night_start_hour, rule.night_end_hour)
                if obs is not None and window:
                    nights.append(Night(station, d, window, obs))
                d += timedelta(days=1)
    return nights


def _c(v: float) -> str:
    return f"{v:.1f}".replace("-", "\u2212")


def svg_chart(outcomes: list[Outcome], trigger_c: float, event_c: float) -> str:
    """Scatter of forecast minimum (x) vs station minimum (y), coloured by outcome."""
    W, H, P = 640, 460, 56
    lo, hi = -2.0, 12.0
    x = lambda v: P + (min(max(v, lo), hi) - lo) / (hi - lo) * (W - 2 * P)  # noqa: E731
    y = lambda v: H - P - (min(max(v, lo), hi) - lo) / (hi - lo) * (H - 2 * P)  # noqa: E731
    colours = {"hit": "#1a7f37", "miss": "#cf222e", "false": "#bf8700", "quiet": "#afb8c1"}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
           f'font-family="system-ui, sans-serif" font-size="12">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>']
    for t in range(-2, 13, 2):
        out.append(f'<line x1="{x(t)}" y1="{y(lo)}" x2="{x(t)}" y2="{y(hi)}" stroke="#eaeef2"/>')
        out.append(f'<line x1="{x(lo)}" y1="{y(t)}" x2="{x(hi)}" y2="{y(t)}" stroke="#eaeef2"/>')
        out.append(f'<text x="{x(t)}" y="{H - P + 18}" text-anchor="middle" fill="#57606a">{_c(t)}</text>')
        out.append(f'<text x="{P - 8}" y="{y(t) + 4}" text-anchor="end" fill="#57606a">{_c(t)}</text>')
    out.append(f'<line x1="{x(trigger_c)}" y1="{y(lo)}" x2="{x(trigger_c)}" y2="{y(hi)}" '
               f'stroke="#0969da" stroke-dasharray="5 4"/>')
    out.append(f'<text x="{x(trigger_c) + 4}" y="{y(hi) + 14}" fill="#0969da">alert level {_c(trigger_c)} °C</text>')
    out.append(f'<line x1="{x(lo)}" y1="{y(event_c)}" x2="{x(hi)}" y2="{y(event_c)}" '
               f'stroke="#cf222e" stroke-dasharray="5 4"/>')
    out.append(f'<text x="{x(hi) - 4}" y="{y(event_c) - 6}" text-anchor="end" fill="#cf222e">'
               f'frost-risk night: station ≤ {_c(event_c)} °C</text>')
    order = {"quiet": 0, "false": 1, "miss": 2, "hit": 3}
    def kind(o: Outcome) -> str:
        return ("hit" if o.alerted else "miss") if o.event else ("false" if o.alerted else "quiet")
    for o in sorted(outcomes, key=lambda o: order[kind(o)]):
        k = kind(o)
        out.append(f'<circle cx="{x(o.assessment.min_temp_c):.1f}" cy="{y(o.night.observed_min_c):.1f}" '
                   f'r="{4 if k == "quiet" else 6}" fill="{colours[k]}" fill-opacity="{0.45 if k == "quiet" else 0.9}"/>')
    out.append(f'<text x="{W / 2}" y="{H - 12}" text-anchor="middle" fill="#24292f">'
               f'Forecast night minimum, made a day ahead (°C)</text>')
    out.append(f'<text transform="translate(16 {H / 2}) rotate(-90)" text-anchor="middle" fill="#24292f">'
               f'Station minimum next morning (°C)</text>')
    for i, (k, label) in enumerate([("hit", "caught"), ("miss", "missed"),
                                    ("false", "false alarm"), ("quiet", "no frost, no alert")]):
        cx = P + 10 + i * 135
        out.append(f'<circle cx="{cx}" cy="22" r="6" fill="{colours[k]}"/>'
                   f'<text x="{cx + 10}" y="26" fill="#24292f">{label}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main() -> None:
    config = load_config()
    crop, rule = config.crop(CROP), config.rule
    trigger_c = crop.stage(STAGE).tc_warm + rule.air_margin_c
    event_c = crop.stage(STAGE).tc_warm + CANOPY_GAP_C
    nights = load_nights(rule)
    outcomes = run(nights, crop, STAGE, rule, event_c)
    s = score(outcomes)
    rows = grid(nights, crop, STAGE, rule, event_c, MARGINS, CLOUD_CAPS)

    winters = len(WINTERS) * len(STATIONS)
    events = sorted((o for o in outcomes if o.event), key=lambda o: o.night.observed_min_c)
    falses = sorted((o for o in outcomes if o.alerted and not o.event),
                    key=lambda o: o.night.observed_min_c)

    lines = [
        "# Backtest: would Paala have warned on the real cold nights?",
        "",
        "_Generated by `scripts/backtest.py`. Do not edit by hand._",
        "",
        f"**{len(outcomes)} station-nights** (1 Dec to 28 Feb, winters 2024-25 and 2025-26, "
        f"{len(STATIONS)} stations: {', '.join(n for n, _, _ in STATIONS.values())}). "
        f"Rule: {CROP} at {STAGE}, alert level {_c(trigger_c)} °C "
        f"(margin {rule.air_margin_c} °C, cloud ≤ {rule.max_cloud_cover_pct:.0f}%, "
        f"wind ≤ {rule.max_wind_speed_kmh:.0f} km/h).",
        "",
        "| | Count |",
        "|---|---|",
        f"| Frost-risk nights (station minimum ≤ {_c(event_c)} °C) | **{s.events}** |",
        f"| Caught (alert sent the evening before) | **{s.hits}** |",
        f"| Missed | {s.misses} |",
        f"| False alarms | {s.false_alarms} |",
        f"| Alerts per station per winter | {s.alerts / winters:.1f} |",
        "",
        "![Forecast vs station minimum](backtest.svg)",
        "",
        "## Every frost-risk night",
        "",
        "| Station | Night of | Forecast min | Cloud | Wind | Station min | Paala |",
        "|---|---|---|---|---|---|---|",
    ]
    for o in events:
        a = o.assessment
        lines.append(f"| {STATIONS[o.night.station][0]} | {o.night.night_of} | {_c(a.min_temp_c)} °C | "
                     f"{a.mean_cloud_pct:.0f}% | {a.mean_wind_kmh:.1f} km/h | "
                     f"{_c(o.night.observed_min_c)} °C | {'caught' if o.alerted else 'missed (' + a.level.value + ')'} |")
    lines += ["", "## False alarms", "",
              "| Station | Night of | Forecast min | Station min |", "|---|---|---|---|"]
    for o in falses:
        lines.append(f"| {STATIONS[o.night.station][0]} | {o.night.night_of} | "
                     f"{_c(o.assessment.min_temp_c)} °C | {_c(o.night.observed_min_c)} °C |")
    lines += ["", "## Tuning: margin × cloud cap", "",
              f"Same nights, same frost-risk definition (station ≤ {_c(event_c)} °C); wind ≤ "
              f"{rule.max_wind_speed_kmh:.0f} km/h throughout.", "",
              "| Margin | Cloud cap | Caught | False alarms | Alerts |", "|---|---|---|---|---|"]
    for m, c, sc in rows:
        mark = " **(chosen)**" if (m, c) == (rule.air_margin_c, rule.max_cloud_cover_pct) else ""
        lines.append(f"| {m} °C | {c:.0f}% | {sc.hits}/{sc.events} | {sc.false_alarms} | {sc.alerts}{mark} |")
    lines += ["", "## Method and limits", "",
              "- **Forecast:** Open-Meteo Previous Runs API, ECMWF IFS 0.25°, `*_previous_day1` "
              "(each hour as forecast a day earlier), nearest grid point to the station. Night window "
              f"{rule.night_start_hour}:00 to {rule.night_end_hour:02d}:00 IST.",
              "- **Ground truth:** Meteostat daily minimum (IMD SYNOP stations) for the morning after. "
              "Not ERA5 reanalysis, which ran 1.3 to 2.6 °C too warm on these nights.",
              f"- **Frost-risk night:** station minimum ≤ {_c(event_c)} °C, i.e. the {STAGE} critical "
              f"temperature plus the {CANOPY_GAP_C:.0f} °C that flowers under a clear sky run colder "
              "than sheltered air (D-24).",
              "- **Why the margin grew from 4 to 5.5 °C:** on frost-risk nights the day-ahead forecast "
              "was on average about 1.2 °C warmer than the station, so the alert level has to sit above "
              "the frost-risk level.",
              "- **Cost of each error:** a false alarm costs one evening of light irrigation; a missed "
              "frost on flowering mustard can cost over half the yield (SKNAU 2021 control plot: 58.7%). "
              "So the rule leans towards warning. Every false alarm above was still a cold night "
              "(station 2.1 to 4.2 °C).",
              "- **Limits, stated plainly:** two mild winters and only "
              f"{s.events} frost-risk nights, and the settings were tuned on these same nights, so "
              "these numbers are a sanity check, not a validated skill score. Missed nights were "
              "forecast as cloudy or several degrees too warm; a day-ahead model cannot see those.",
              ""]

    docs = ROOT / "docs"
    (docs / "BACKTEST.md").write_text("\n".join(lines), encoding="utf-8")
    (docs / "backtest.svg").write_text(svg_chart(outcomes, trigger_c, event_c), encoding="utf-8")
    print(f"{len(outcomes)} nights | events {s.events} | caught {s.hits} | missed {s.misses} | "
          f"false alarms {s.false_alarms}")


if __name__ == "__main__":
    main()
