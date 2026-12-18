# Decision log

Each decision records what we chose and why. New decisions are added at the bottom with the next number.

| ID | Date | Decision | Why |
|---|---|---|---|
| D-01 | 2026-12-18 | **Build a frost-night alert (Option A), not a potato late-blight alert (Option B).** Main case: mustard in the Rajasthan–Punjab–Haryana belt. | Frost fits the winter theme without explanation, the same engine scales to many crops and states, and the advice is physical (irrigation, smoke, covers) rather than chemical. Blight stays the fallback if mustard thresholds can't be sourced reliably. |
| D-02 | 2026-12-18 | **The frost decision is made in deterministic code. The AI (Bedrock) only writes the message.** | A crop-loss warning must be explainable and testable. An LLM can phrase advice well but must not decide whether a frost is coming. |
| D-03 | 2026-12-18 | **Bedrock may only use approved guidance** (FAO frost manual, ICAR and state agricultural university advisories). It never invents doses or new practices. | Wrong farming advice causes real losses. Limiting the source text keeps the advice traceable. |
| D-04 | 2026-12-18 | **Science base: the FAO frost protection manual (Vol. 1 and 2) and the University of Florida FAWN freeze-alert design.** | Published, widely used sources. FAWN shows a working alert system built on a grower's chosen critical temperature. |
| D-05 | 2026-12-18 | **Crop critical temperatures come from cited sources only, per growth stage.** No value is guessed. | Thresholds drive every alert, so each one must be checkable. |
| D-06 | 2026-12-18 | **Crops are configuration (one row per crop and stage), not code.** | Adding a crop, region or the blight fallback becomes a config change, not a rewrite. |
| D-07 | 2026-12-18 | **Forecast input: Open-Meteo.** Live alerts use the Forecast API. Replay and backtest use the Previous Runs API, model `ecmwf_ifs025`, `*_previous_day1` variables. | Free and needs no key. Previous Runs gives what the forecast actually said the day before (archive from Dec 2024). The Historical Forecast API is close to observed weather, so it would make a backtest look better than it is. |
| D-08 | 2026-12-18 | **Don't use forecast soil temperature.** Use air temperature, dew point, cloud cover and wind. | Soil temperature is empty in the Previous Runs archive for every model we tested. Clear sky, calm wind and dry air are the standard signs of a radiation frost. |
| D-09 | 2026-12-18 | **Ground truth: Meteostat station daily minimums (bulk files), not ERA5 reanalysis.** | ERA5 read 1.3–2.6 °C warmer than the stations on the coldest nights at Amritsar, Ludhiana and Ganganagar, so it would hide frost nights. The station list's inventory dates are out of date; the bulk daily files hold newer rows. |
| D-10 | 2026-12-18 | **Backtest counts only nights that have a station reading.** | Missing days must not count as "no frost". |
| D-11 | 2026-12-18 | **Demo replay night: Ganganagar, forecast of Jan 13, 2026.** The station recorded −0.6 °C on Jan 14, 2026. | A real, recent frost night with both an archived forecast and a measured minimum. |
| D-12 | 2026-12-18 | **Channel: WhatsApp (Meta Cloud API), not Telegram.** | Farmers are far more likely to use WhatsApp. Voice notes work for farmers who prefer not to read. |
| D-13 | 2026-12-18 | **Proactive alerts use a pre-approved Utility template. The farmer's reply opens the 24-hour window for the full voice note.** | WhatsApp only allows template messages to start a conversation with a business. |
| D-14 | 2026-12-18 | **Judges get a public web demo that runs the real flow but never sends to a phone.** | Meta's test number reaches only 5 verified phones, so judges can't receive real messages. |
| D-15 | 2026-12-18 | **One `send_message()` function picks the channel:** real farmers go to WhatsApp, demo farmers only to the database. | Keeps the demo and the real path on the same code, and makes it impossible for the public demo to message real numbers. |
| D-16 | 2026-12-18 | **Voice notes are sent as MP3.** | WhatsApp accepts MP3 audio. Polly doesn't produce WhatsApp's native voice-note format (Opus). |
| D-17 | 2026-12-18 | **Language: English plus the farmer's state language, chosen in the first message.** | One farmer, one language from the start. |
| D-18 | 2026-12-18 | **Every alert includes a "why this alert" line** (forecast minimum, sky, wind, and the crop's critical temperature). | Farmers and judges can see exactly what triggered the warning. |
| D-19 | 2026-12-18 | **Optional second case: hill districts (Darjeeling, Gangtok, Shillong, Kohima), live alerts only.** Added only if the main case, web demo and backtest are done by Saturday afternoon. | Hills have frost nights this week for a live demo, but station data there is too thin for a backtest. |
| D-20 | 2026-12-18 | **Use the team's existing AWS account with a $5 budget alert.** | Existing accounts don't get new-customer credits. The design stays within a few dollars. |
| D-21 | 2026-12-18 | **Secrets (WhatsApp token, app secret) live in AWS Secrets Manager or SSM, never in the repo.** | The repo is public. |
| D-22 | 2026-12-18 | **Use only real data and sources. No made-up farmers, quotes or testimonials.** | Honesty with judges, and the rules disqualify misleading work. |
