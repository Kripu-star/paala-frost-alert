# Paala — frost-night alerts for farmers, by phone call and WhatsApp

[![CI](https://github.com/Kripu-star/paala-frost-alert/actions/workflows/ci.yml/badge.svg)](https://github.com/Kripu-star/paala-frost-alert/actions/workflows/ci.yml)

> **Status: deployed on AWS (WinterHacks, Dec 17–20, 2026).** Live demo: https://main.d361jlpah1fevq.amplifyapp.com · Telegram bot: [t.me/PaalaSahayakBot](https://t.me/PaalaSahayakBot). Everything below is built and running unless it sits under the Roadmap.

> ### 📞 Can I call Paala or message it on WhatsApp myself?
> **Not yet, and that is not a broken link.** Both channels are built, deployed and tested end to end on real phones (you can see it in our video), but today they only reach phones we have registered:
> - **Phone line (+1 737 221 2163):** it runs on a free **Twilio trial**, which only calls back phone numbers verified on our account. If you give it a missed call from another phone, nothing comes back. Production needs an Indian number from an Indian provider (Exotel or Knowlarity).
> - **WhatsApp:** Meta **locked our new WhatsApp Business account** during setup, so live WhatsApp runs on the **360dialog sandbox**, which only reaches testers who registered their own number (25 messages each). The QR code for farmers goes on the site once Meta approves our business number.
> - **Try it now, open to everyone:** **[t.me/PaalaSahayakBot](https://t.me/PaalaSahayakBot)** on Telegram runs the very same bot: press **Start** for the setup chat, or send **/demo** for the real alert of 13 January 2026 with the Hindi voice note. The [web demo](https://main.d361jlpah1fevq.amplifyapp.com) replays the call and the WhatsApp chat without needing a phone.
>
> Opening up is mostly paperwork: WhatsApp needs only a production number (360dialog or Twilio use the same code, with new keys in Secrets Manager); the phone line needs an Indian number, which means a small adapter for that provider next to the Twilio one.

**Paala** (पाला, "frost") warns a farmer **the evening before a frost night**: a Hindi **phone call** for any phone, or a **WhatsApp** message with a voice note for smartphones. It says what to do that evening, such as a light irrigation, and records whether they did it with one key press or one tap.

The idea in one line: **crop frost alerts in the style of Florida's FAWN freeze alerts, built on the FAO frost manual, adapted for Indian crops, delivered on the phone the farmer already has, in their language.**

---

## The problem

- On clear, calm, dry winter nights the ground loses heat fast. The crop canopy can drop below freezing even when the 2 m air temperature reads a few degrees above zero.
- Mustard in the Rajasthan–Punjab–Haryana belt is especially exposed at flowering and pod stage.
- The fix is cheap if it happens **the same evening**: a light irrigation, not disturbing the soil, or the IMD-advised spray. A warning the next morning is too late.
- Existing agromet advisories are mostly district-level text, issued twice a week. Paala works on **one farm's location**, checks **hour by hour through the night**, is **specific to the crop and its stage**, and arrives **in the evening at the hour the farmer chose (4, 5 or 6 pm), while there is still daylight to act**.

**A real night we replay in the demo:** Ganganagar (Rajasthan). On **Jan 13, 2026**, the day-ahead forecast pointed to a cold, clear night. On **Jan 14, 2026**, the IMD station recorded a minimum of **−0.6 °C**. (Station data: Meteostat, station 42123.)

---

## How it works

```mermaid
flowchart LR
    EB["EventBridge Scheduler<br/>4, 5, 6 pm IST"] --> L["Lambda: evening check"]
    OM["Open-Meteo forecast<br/>temp, dew point, cloud, wind"] --> L
    DB[("DynamoDB<br/>farmers, alerts, replies")] --> L
    L --> R{"Frost rule<br/>(code, not AI)"}
    R -- "risk" --> MSG["Message from IMD guidance<br/>Hindi / English templates,<br/>Punjabi / Bengali via Amazon Translate"]
    MSG --> PO["Amazon Polly<br/>Hindi voice note"] --> S3[("S3")]
    MSG --> CALL["Phone call (Twilio)<br/>press 1 done / 2 not done"]
    MSG --> WA["WhatsApp (360dialog)<br/>buttons + voice note"]
    MSG --> TG["Telegram<br/>open test line"]
    CALL & WA & TG -- "replies, sign-ups" --> API["API Gateway + Lambda<br/>webhooks"] --> DB
    MC["Missed call"] --> API
    AMP["Amplify<br/>public web demo"] --> API
```

1. **Joining.** Any phone: one **missed call**, then Paala calls back with a Hindi keypad menu (crop stage, village PIN code). Smartphone: a **WhatsApp** chat, set up with taps (language, field pin or district, crop, stage, alert time). Each farmer is one record in **DynamoDB**.
2. **Every evening** **EventBridge Scheduler** runs a **Lambda** at 4, 5 and 6 pm IST; each farmer is checked at the hour they chose. It pulls that field's hourly forecast for the night from **Open-Meteo**.
3. **The frost decision is made in code, never by AI.** The rule compares the night's forecast minimum, cloud and wind with the crop's critical temperature at its current stage (FAO), with a safety margin tuned by a backtest on two real winters. The stage keeps up with the crop: it moves on by days since an estimated sowing date. Crops are configuration, not code.
4. **Only on a risky night** Paala builds the message from the IMD cold-wave guidance in `data/crops.yaml`: Hindi and English written by us, doses copied word for word with a safety line; Punjabi and Bengali through **Amazon Translate**, refused if a single number changes.
5. **Amazon Polly** reads it as a Hindi voice note, kept in **S3**.
6. Paala reaches the farmer on their channel: a **phone call** (Twilio) that plays the voice note and ends with "press 1 if done, 2 if not", or **WhatsApp** (360dialog) with ✅/❌ buttons and the voice note. **Telegram** runs the same bot as an open test line.
7. The **reply comes back** through **API Gateway** to a webhook Lambda and is stored in DynamoDB. Answers to demo alerts are stored separately, so the action rate counts only real frost nights.
8. **Amplify** hosts the public web demo. **Amazon Bedrock** can reword the opening sentence (never the actions), and is off until AWS finishes verifying our account; nothing depends on it.

Every alert carries a **"why this alert"** line, for example: _"Forecast minimum 1.6 °C around 07:00, cloud 29%, wind 2.2 km/h. Mustard at flowering is damaged from −2.0 °C; on a clear, calm night the crop runs colder than the air, so Paala warns at 3.5 °C or below."_

---

## Judge in 90 seconds

**Live demo: https://main.d361jlpah1fevq.amplifyapp.com** (AWS Amplify, calling our API on AWS Lambda in Mumbai). It never sends to any phone.

**Try the real bot, right now:** open **[t.me/PaalaSahayakBot](https://t.me/PaalaSahayakBot)** on Telegram. Press **Start** for the same setup chat farmers get on WhatsApp (language, field, crop, stage, alert time, then tonight's real forecast check), or send **/demo** for the actual alert of 13 January 2026 with the Hindi voice note and reply buttons. Telegram is our open test line, because WhatsApp and the phone line only reach registered testers until Meta and an Indian number provider approve us; farmers use the call and WhatsApp.

1. Click **"Try it as a Ganganagar farmer →"**. It replays the real forecast for the night of 13 Jan 2026, made the day before; the weather station recorded −0.6 °C the next morning.
2. **📞 Phone call** tab: the missed-call sign-up, then the evening call. Press **Answer** to hear the Hindi voice note (Amazon Polly, served from S3), then press 1 or 2.
3. **📱 WhatsApp** tab: the five-tap setup chat and the same alert as a message with ✅/❌ buttons. Switch the stage: seedling mustard is hardier, so Paala stays quiet for it on the same night.
4. Read the **"why this alert"** card and the night chart: forecast low, cloud, wind, the crop's damage temperature, and what the station recorded.

API, if you prefer curl: `curl -X POST https://lqsdlt182a.execute-api.ap-south-1.amazonaws.com/demo/replay -d '{"stage":"flowering","lang":"hi"}'` (contract in [`frontend/API.md`](frontend/API.md)). Live WhatsApp runs on the 360dialog sandbox and the phone line on a Twilio trial, so both reach registered testers only; that's why Telegram is the open test line.

---

## The science

| Source | What we use it for |
|---|---|
| [FAO, Frost Protection: fundamentals, practice and economics, Vol. 1](https://www.fao.org/4/y7223e/y7223e00.htm) and [Vol. 2](https://www.fao.org/4/y7231e/y7231e00.htm) | Frost physics, radiation frost conditions, minimum-temperature forecasting, critical temperatures, protection methods |
| [University of Florida FAWN Cold Protection Toolkit](https://fawn.ifas.ufl.edu/tools/coldp) | Reference design: alerts sent at a grower's chosen critical temperature |
| [IMD, Dos and Don'ts for cold wave / ground frost in agriculture](https://mausam.imd.gov.in/mumbai/mcdata/eng_cwave.pdf) | The protective actions in every alert, and the spray doses, copied word for word |
| [Rajasthan Agriculture Department frost advisory (Jan 2026)](https://firstindianews.com/news/the-agriculture-department-has-issued-an-advisory-for-farmers-in-rajasthan-advising-them-to-protect-their-crops-from-frost) | Confirms the same actions for mustard in Rajasthan this season |
| [Singh et al. 2021, SKNAU Jobner](https://www.thepharmajournal.com/archives/2021/vol10issue4/PartM/10-4-117-406.pdf) | Field trial in mustard: 58.7% yield loss unprotected vs 10–15% with the advised spray |

**Mustard critical damage temperatures by growth stage** (FAO Table 4.5, values for white mustard, used as the closest listed proxy for Indian mustard):

| Stage | Critical range (°C) | Alert uses |
|---|---|---|
| Seedling / vegetative | −4 to −6 | −4 |
| Flowering (most sensitive) | −2 to −3 | −2 |
| Pod formation | −3 to −4 | −3 |

Flowers and pods under a clear sky run colder than the 2 m air temperature a forecast gives, so FAO advises starting protection at a higher air temperature than these tables. Paala adds a safety margin of 5.5 °C, a design parameter tuned by the backtest below, so for flowering mustard it warns when the forecast night minimum is 3.5 °C or lower on a clear, calm night. Protective actions come from the [IMD guide for cold wave and ground frost in agriculture](https://mausam.imd.gov.in/mumbai/mcdata/eng_cwave.pdf). The full configuration, with a source for every value, is in [`data/crops.yaml`](data/crops.yaml).

---

## Data

| Need | Source | Notes |
|---|---|---|
| Live forecast | [Open-Meteo Forecast API](https://open-meteo.com/en/docs) | Free, no API key |
| What the forecast said the day before (replay and backtest) | Open-Meteo Previous Runs API, model `ecmwf_ifs025`, `*_previous_day1` variables | Archive starts Dec 2024. Temperature, dew point, cloud and wind are available; soil temperature is empty |
| What actually happened | [Meteostat](https://meteostat.net) station daily minimums (bulk files) | Ganganagar 42123, Amritsar 42071, Ludhiana 42099, Patiala 42101, and others. ERA5 reanalysis is not used as ground truth: it reads 1.3–2.6 °C too warm on cold nights at these stations |

### Backtest: two real winters, four stations

For every night from 1 Dec to 28 Feb in winters 2024-25 and 2025-26 at Ganganagar, Amritsar, Ludhiana and Patiala (**692 station-nights**), we took the forecast made **the day before**, ran the rule for mustard at flowering, and checked what the station recorded the next morning. A frost-risk night is a station minimum of 2 °C or below (the −2 °C flowering threshold plus the 4 °C that flowers under a clear sky run colder than the air).

| | Count |
|---|---|
| Frost-risk nights | **7** |
| Caught the evening before | **4** (first version of the rule: 1) |
| Missed | 3 (forecast cloudy or several degrees too warm) |
| False alarms | 5, every one still a cold night (station 2.1 to 4.2 °C) |
| Alerts per place per winter | about 1 |

![Forecast vs station minimum](docs/backtest.svg)

**What the backtest changed:** the first rule (margin 4 °C, cloud ≤ 30%) caught only 1 of 7, because the day-ahead forecast ran about 1.2 °C too warm on the coldest nights. The margin is now 5.5 °C and the cloud cap 50%. Two mild winters give only 7 events, and we tuned on them, so treat this as a sanity check rather than a proven skill score. Full table, every night and the tuning grid: [`docs/BACKTEST.md`](docs/BACKTEST.md). Rerun it with `.venv/bin/python scripts/backtest.py`.

---

## AWS services

Everything runs in **Asia Pacific (Mumbai), ap-south-1**, deployed with one SAM template ([`infrastructure/template.yaml`](infrastructure/template.yaml)).

| Service | Role | Status |
|---|---|---|
| Amazon EventBridge Scheduler | Runs the frost check at 4, 5 and 6 pm IST; each farmer at the hour they chose | Live |
| AWS Lambda | Six functions: evening frost check, demo API, phone calls and missed-call sign-up, WhatsApp webhooks (360dialog and Twilio) and the Telegram webhook | Live |
| Amazon API Gateway (HTTP API) | Demo API and every webhook, throttled to 10 requests/s | Live |
| Amazon Polly | Hindi voice note (Kajal, neural) | Live |
| Amazon Translate | Punjabi and Bengali messages, machine translated with a number check | Live |
| Amazon S3 | Voice notes, private, shared through short-lived signed links | Live |
| Amazon DynamoDB | Subscribers, every alert decision, farmer replies | Live |
| AWS Secrets Manager | Twilio, 360dialog and Telegram credentials and webhook tokens, never in the repo | Live |
| Amazon CloudWatch | Logs for every function; error alarms on the evening check, the phone line and the WhatsApp conversation | Live |
| AWS Amplify | Public web demo | Live |
| Amazon Bedrock | Optional: rewords the opening sentence only. Off while AWS completes account verification ("Operation not allowed"); the alert never depends on it (D-28, D-30) | Wired, off |

**Cost per farmer per winter (estimate, list prices as we understand them in Dec 2026; check before scaling):**

| Item | Per farmer per winter |
|---|---|
| 90 evening checks (Lambda, DynamoDB, Open-Meteo free) | well under ₹1 |
| Alerts: the backtest saw about **1 alert per place per winter**; budget for up to 5 | |
| Polly voice note, about 800 characters per alert (neural: about $16 per million characters) | about ₹1 per alert, less when farmers share a district and stage (same text, synthesised once) |
| WhatsApp alert (Meta utility template rate for India, about ₹0.12) | about ₹0.12 per alert |
| Phone call, about 2 minutes, through an Indian provider in production (Exotel or Knowlarity, roughly ₹0.5–1 per minute) | about ₹1–2 per alert |

**Under ₹15 (about $0.20) per farmer per winter even at 5 alerts on the phone line, and a few rupees on WhatsApp**, against a yield loss of over half the crop on an unprotected frost night at flowering (SKNAU 2021 control plot: 58.7%). Today it runs on free tiers and trial credits.

---

## Run it locally

The frost engine runs on its own, with no AWS account or WhatsApp. Python 3.12:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
cd backend && ../.venv/bin/python -m pytest -q && cd ..   # 171 tests, also run by CI on every push
.venv/bin/python scripts/replay.py
```

`scripts/replay.py` replays the Ganganagar night of Jan 13–14, 2026: it fetches what the forecast said a day ahead, runs the frost rule, and prints the decision, the "why this alert" line, and the station's recorded minimum. Use `--lat --lon --night --station --stage` for other nights.

### Deploy to AWS

Needs the AWS CLI (configured for ap-south-1), SAM CLI and Python 3.12. All channel credentials (Twilio, 360dialog, Telegram and the webhook tokens) go into one Secrets Manager secret first, as JSON with the keys from `.env.example`:

```bash
aws secretsmanager create-secret --region ap-south-1 --name paala/twilio --secret-string file://twilio.json
sam build -t infrastructure/template.yaml
sam deploy --stack-name paala-dev --region ap-south-1 --resolve-s3 --capabilities CAPABILITY_IAM \
  --parameter-overrides Stage=dev TwilioSecretArn=<secret ARN> PublicApiUrl=<ApiUrl output>
```

On the very first deploy leave `PublicApiUrl` out, then deploy again with the `ApiUrl` output: the call-back URLs for Twilio need it, and the template can't reference its own API there without a circular dependency. The outputs give `ApiUrl` (set it as `VITE_API_URL` for the web demo) and `WebhookUrl` (paste it into the Twilio sandbox settings). To send yourself the Ganganagar replay on WhatsApp, add your number to the subscribers table, join the sandbox, then:

```bash
aws lambda invoke --region ap-south-1 --function-name paala-dev-nightly \
  --cli-binary-format raw-in-base64-out --payload '{"scenario": "ganganagar-2026-01-13"}' out.json
```

The web demo works without any of this: with `VITE_API_URL` empty it uses a mock built by the same code (`frontend/scripts/export_mock.py`).

---

## The WhatsApp conversation

A farmer starts the chat (QR code or `wa.me` link from a KVK poster or extension worker), and Paala sets them up with taps, not typing:

1. **Language:** हिंदी, English, ਪੰਜਾਬੀ or বাংলা (the last two machine translated by Amazon Translate and labelled).
2. **Field:** share a WhatsApp location pin, or pick a district.
3. **Crop:** mustard today; wheat and gram are listed as coming.
4. **Stage:** seedling, flowering or pod formation.
5. **Alert time:** 4, 5 or 6 pm.

It then answers at once with tonight's frost check for that field. From then on it messages only on risky nights, with reply buttons (✅ हो गया / ❌ नहीं हो पाया) and the Hindi voice note. "बदलें" / "change" opens a menu to change language, location, crop and stage, or time; "बंद" / "stop" pauses. Each farmer is one record in DynamoDB.

## Telegram: the open test line

The same conversation (`backend/services/onboarding.py`) and alerts run on Telegram as **@PaalaSahayakBot**, so anyone can try the real thing without being on a tester list. `backend/services/telegram.py` turns Paala's WhatsApp-format messages into Bot API calls (buttons and list rows become inline buttons); `backend/handlers/telegram_webhook.py` serves `POST /webhook/telegram` and accepts only requests with the secret registered via `setWebhook`. `/demo` sends the 13 January 2026 alert at once. Set up with `.venv/bin/python scripts/set_telegram_webhook.py` after a deploy.

## Phone call alert (Twilio Voice)

On an alert night the evening check also **calls the farmer**: Twilio rings the phone, plays the Hindi voice note, and the farmer presses **1** (done) or **2** (not done). The key press is stored in DynamoDB like a WhatsApp reply. No smartphone or reading is needed, and it works on a Twilio trial account.

- Code: `place_call()` in `backend/services/messenger.py`; `backend/handlers/voice_webhook.py` serves `POST /voice/alert` (what to play) and `POST /voice/reply` (the key pressed). Each request must carry a valid `X-Twilio-Signature`, or, because Twilio's trial leaves some webhooks unsigned, the secret token Paala puts in every URL it hands Twilio plus our own account SID.
- Channels: a subscriber's `channels` field (`"voice"`, `"whatsapp"` or both, comma separated), else the `ALERT_CHANNELS` variable, else both.
- Trial limits: only verified numbers can be called (Console → Phone Numbers → Verified Caller IDs), India must be allowed (Voice → Settings → Geo permissions), and each call opens with Twilio's trial notice and a key press.

## Missed-call sign-up

A farmer joins with **one missed call**, no app or internet needed:

1. They call the Paala number (demo: **+1 737 221 2163**, a Twilio trial number, so only phones verified on our Twilio account get the call-back). The call is rejected as busy, so it costs them nothing.
2. A few seconds later Paala calls back and asks in Hindi, on the keypad: the crop (only when more than one is configured), its growth stage, and the village **PIN code**.
3. They hear: "आपका पंजीकरण हो गया… आपका पाला नंबर है चार, आठ, दो, सात, एक, पाँच" ("You're registered… your Paala number is 4, 8, 2, 7, 1, 5", read as Hindi number words). From that evening on they get the frost-night phone call.

Each farmer gets a random 6-digit **Paala ID** (`farmer_id`). It isn't derived from the phone number, so farmers can quote it to a KVK or dealer; it's stored on their alert records too. A returning caller keeps their ID and just updates crop, stage and place.

The PIN code is located with India Post (district and state), then OpenStreetMap (the PIN itself), with Open-Meteo's place search as a backup. Only a match in the PIN's own state is accepted; otherwise the call asks again rather than send another region's forecast.

- Code: `backend/services/signup.py` (IDs, PIN lookup, Hindi menus) and `backend/handlers/signup_flow.py`, behind `POST /voice/incoming` and `POST /voice/signup` in the voice Lambda.
- Set up: in the Twilio console, set the number's **A call comes in** webhook to the stack output `MissedCallUrl` (HTTP POST).
- Trial limits: Twilio can only call back verified numbers. In production this needs an Indian number from an Indian provider (Exotel, Knowlarity), since farmers won't call or answer a US number.

## WhatsApp providers: 360dialog (live) and Twilio (backup)

> **Status:** live WhatsApp alerts are sent through the **360dialog WhatsApp sandbox** (Meta's Cloud API format, no Meta business account needed): the evening job on AWS Lambda sends the full Hindi alert as text, then the Polly voice note, and the farmer's "हो गया" / "नहीं" reply comes back to a webhook on API Gateway and is stored in DynamoDB. The sandbox reaches only the tester's own number (25 messages), which is why the public web demo runs the same flow without sending. The Twilio path below is also built and tested; Twilio's trial only sends pre-approved templates (`21654`), and our Meta business account was locked (`131031`), so 360dialog is the live provider (D-31).

To set up 360dialog, put the sandbox keys in `.env.local` (one per tester) and run `.venv/bin/python scripts/load_sandbox_keys.py`: it stores them in Secrets Manager, points each key's webhook at the stack's `/webhook/d360` route and restarts the functions that cache the secret.

Paala sends and receives WhatsApp messages through the **Twilio WhatsApp API** (trial sandbox). The code is in `backend/services/messenger.py` (sending, signature check, reply parsing) and `backend/handlers/whatsapp_webhook.py` (inbound webhook).

### Join the sandbox (testers and judges)
1. Open a WhatsApp chat with **+1 737 250 8034**.
2. Send the join code: `join twilio-trial`.
3. Once joined, your phone can receive Paala alerts and reply **done** or **not done**.

### Settings
Copy `.env.example` to `.env` in the repo root and fill in the values from the Twilio Console. `.env` is gitignored; never commit it. In AWS the same values come from SSM / Secrets Manager.

```env
TWILIO_ACCOUNT_SID=your_account_sid
TWILIO_AUTH_TOKEN=your_auth_token
TWILIO_WHATSAPP_FROM=whatsapp:+17372508034
TWILIO_ALERT_CONTENT_SID=HX...           # approved template for the first message
TWILIO_WEBHOOK_URL=https://<public-url>/webhook/whatsapp
```

### Rules that shape the messages
- Both numbers carry a `whatsapp:` prefix.
- Outside the 24-hour window after the farmer last wrote to us, only a pre-approved Content template (`ContentSid`) can be sent. Inside it, free text and the MP3 voice note (a public `MediaUrl`) are allowed.
- Demo farmers never reach Twilio: `send_message()` only returns what it would have sent.

### Webhook
1. Expose the backend, e.g. `ngrok http 8000`, or use the deployed API URL.
2. In the Twilio Console → **Try it out → Send a WhatsApp message → Sandbox settings**, set **When a message comes in** to `https://<public-url>/webhook/whatsapp` (POST).
3. Set `TWILIO_WEBHOOK_URL` to that exact URL. The webhook rejects any request whose `X-Twilio-Signature` doesn't match, and replies with TwiML (`text/xml`).

---

## Roadmap

- **Indian phone number** (Exotel or Knowlarity) so any farmer can give a missed call and get calls from a local number; **Meta approval** of a WhatsApp business number so the QR code can go on KVK posters.
- **Sowing date asked directly** (and per-variety timings) to sharpen the automatic stage, which today is estimated from the stage the farmer reports.
- **Morning follow-up** after an alert night ("did frost fall, how is the crop?", with a photo option): ground truth from farmers to tune the rule beyond two winters of station data.
- **Voice questions:** a farmer sends a voice note, Amazon Transcribe (Hindi) turns it into text, the answer comes back as a Polly voice note, with Bedrock once it is enabled.
- **More crops and regions** through configuration once their thresholds are verified (wheat, gram, potato; hill districts such as Darjeeling and Sikkim).
- **Stop from the keypad** on the phone line (WhatsApp and Telegram already have "बंद" / "stop").

---

## Decisions and limitations

- The frost decision is deterministic code with sourced thresholds. AI only translates (Amazon Translate, with a number check) and, when enabled, rewords one sentence.
- Forecasts cover a grid, not a single field. Low-lying fields can run colder than the forecast.
- The backtest has only 7 frost-risk nights in two mild winters, and the rule was tuned on them: a sanity check, not a proven skill score.
- The crop stage moves on by itself, from a sowing date estimated when the farmer names a stage (midway through it) and typical mustard timings (about 0–45 days seedling, 45–75 flowering, 75–120 pods). Varieties differ by a week or two, so WhatsApp and Telegram farmers get a one-line note when it changes and can correct it; phone-line farmers correct it with another missed call.
- Trials and sandboxes: the phone line (Twilio trial, US number) calls back only verified phones; WhatsApp (360dialog sandbox) reaches registered testers only, 25 messages per key; Meta locked our own business account. Telegram is the open test line.
- Hindi and English texts are written by the team; Punjabi and Bengali are machine translated and labelled as such.
- The public web demo never sends to a phone.

A full decision log lives in [`docs/DECISIONS.md`](docs/DECISIONS.md).

---

## Privacy

- A farmer joins only by contacting Paala first (a missed call or a WhatsApp message), which is their consent.
- We store what alerts need: phone number (to call or message them), crop, stage, field location (from a PIN code, a district or a shared pin), language and alert time; and each alert and reply. Farmers on the phone line also get a random 6-digit Paala ID to quote at a KVK or shop.
- "बंद" / "stop" pauses alerts on WhatsApp and Telegram; on the phone line, a farmer can ask us to stop (keypad option on the roadmap).
- Numbers are never shared or used for anything but frost alerts. Logs never record phone numbers; credentials live in Secrets Manager.

---

## AI tools used

- **Claude Code (Anthropic)** helped with research (frost thresholds, IMD guidance, data sources), planning, code, tests and documentation. Design decisions, testing on real phones and every merge were ours; the decision log records why each choice was made.

---

## Team **Stoicy**

- **Pushpam** ([@Kripu-star](https://github.com/Kripu-star)): idea and research (frost thresholds, IMD guidance, data sources), frost engine and backtest, alert messages, Polly and Translate, the AWS deployment (SAM, Lambda, EventBridge, DynamoDB, S3, Secrets Manager), the WhatsApp bot (360dialog) and the Telegram test line.
- **Mayank** ([@Mayank9207](https://github.com/Mayank9207)): the web demo (React, the phone-call story), Twilio WhatsApp integration, phone-call alerts, and the missed-call sign-up with PIN lookup and Paala ID.

---

## License

[MIT](LICENSE)
