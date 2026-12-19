# Demo API contract (draft)

The web demo (`frontend/`) calls these endpoints. The Lambda (`backend/handlers/demo_api.py`) must return exactly these shapes. Until it exists, the frontend uses a mock with the same shapes, filled with real numbers from the frost rule run on `backend/tests/fixtures/ganganagar_2026-01-13_previous_day1.json`.

The base URL comes from `VITE_API_URL`. When it is empty, the frontend uses the mock.

All requests and responses are JSON. Temperatures are °C, wind is km/h, cloud is %, times are local IST (`YYYY-MM-DDTHH:MM`, no offset). No endpoint ever sends to a phone: every alert goes through `send_message()` with a demo recipient (D-14, D-15).

---

## `POST /demo/replay`

Replays a past night: the forecast from the day before, the rule's decision, and what the weather station recorded.

Request:
```json
{ "scenario": "ganganagar-2026-01-13", "crop": "mustard", "stage": "flowering", "lang": "en" }
```
`stage` is one of `vegetative`, `flowering`, `pod`. Only one scenario exists for now.

Response `200`:
```json
{
  "alert_id": "demo-7f3c…",
  "place": { "name": "Ganganagar, Rajasthan", "lat": 30.0, "lon": 74.0 },
  "night_of": "2026-01-13",
  "forecast_source": "Open-Meteo Previous Runs, ecmwf_ifs025, previous_day1",
  "hourly": [
    { "time": "2026-01-13T18:00", "temp_c": 11.4, "dew_point_c": 7.1, "cloud_pct": 0, "wind_kmh": 3.1 }
  ],
  "assessment": {
    "level": "alert",
    "trigger": "radiation",
    "crop": "mustard",
    "stage": "flowering",
    "stage_label": "Flowering",
    "min_temp_c": 1.6,
    "min_temp_time": "2026-01-14T07:00",
    "mean_cloud_pct": 29.1,
    "mean_wind_kmh": 2.2,
    "min_dew_point_c": 1.6,
    "critical_c": -2.0,
    "trigger_c": 2.0,
    "clear_sky": true,
    "calm": true
  },
  "why": "Forecast minimum 1.6 °C around 07:00, cloud 29%, wind 2.2 km/h. Mustard at flowering is damaged from −2.0 °C; …",
  "message": {
    "text": "…advisory text…",
    "actions": [
      { "id": "evening_light_irrigation", "text": "…", "source": "imd_cold_wave" },
      { "id": "mustard_spray", "text": "…", "safety": "…", "verbatim": true, "source": "imd_cold_wave" }
    ],
    "audio_url": null,
    "generated_by": "config"
  },
  "delivery": { "channel": "demo", "status": "demo" },
  "observed": { "station": "Ganganagar (Meteostat 42123)", "date": "2026-01-14", "min_temp_c": -0.6 },
  "rule": { "max_cloud_cover_pct": 30, "max_wind_speed_kmh": 10, "air_margin_c": 4.0 }
}
```

- `level` is `alert`, `watch` or `none`. `trigger` is `direct`, `radiation` or `null`.
- When `level` is not `alert`, `message` is `null` (no message is sent), but `why` is still given.
- `message.generated_by` is `config` (text built from `data/crops.yaml` actions) or `bedrock`. `audio_url` is `null` until Polly is wired; the UI then shows "not recorded yet" instead of a player.
- `observed` is `null` if the station has no reading.
- `rule` echoes the rule parameters from `data/crops.yaml`, so the page can explain the decision.

## `POST /demo/reply`

Stores the farmer's reply to a demo alert, like a real WhatsApp reply.

Request:
```json
{ "alert_id": "demo-7f3c…", "reply": "done" }
```
`reply` is `done` or `not_done`.

Response `200`:
```json
{ "alert_id": "demo-7f3c…", "reply": "done", "saved_at": "2026-12-19T18:42" }
```

## `GET /demo/live?lat=29.92&lon=73.92&crop=mustard&stage=flowering`

"Live tonight": the same rule on the current forecast (Open-Meteo Forecast API) for tonight. Response has the same shape as `/demo/replay`, with `observed: null` and `forecast_source` set to the live API.

## Errors

Any error returns a non-2xx status with:
```json
{ "error": "forecast_unavailable", "detail": "Open-Meteo did not respond" }
```
Codes: `bad_request`, `forecast_unavailable`, `insufficient_data`, `rate_limited`, `internal`.
