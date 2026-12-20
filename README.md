# Paala — frost-night alerts for farmers, on WhatsApp

> **Status: in progress (WinterHacks, Dec 17–20, 2026).** This README describes the design. Items marked _planned_ are not built yet.

**Paala** (पाला, "frost") warns a farmer **the evening before a frost night**, on WhatsApp, with a voice note in their language. It tells them the one protective action to take, such as light irrigation that evening, and records whether they took it.

The idea in one line: **crop frost alerts in the style of Florida's FAWN freeze alerts, built on the FAO frost manual, adapted for Indian crops, delivered on WhatsApp in the farmer's language.**

---

## The problem

- On clear, calm, dry winter nights the ground loses heat fast. The crop canopy can drop below freezing even when the 2 m air temperature reads a few degrees above zero.
- Mustard in the Rajasthan–Punjab–Haryana belt is especially exposed at flowering and pod stage.
- The fix is cheap if it happens **the same evening**: light irrigation, smoke or covers. A warning the next morning is too late.
- Existing agromet advisories are mostly district-level text, issued twice a week. Paala works on **one farm's location**, checks **hour by hour through the night**, is **specific to the crop and its stage**, and arrives **in the afternoon, while there is still time to act**.

**A real night we replay in the demo:** Ganganagar (Rajasthan). On **Jan 13, 2026**, the day-ahead forecast pointed to a cold, clear night. On **Jan 14, 2026**, the IMD station recorded a minimum of **−0.6 °C**. (Station data: Meteostat, station 42123.)

---

## How it works

```mermaid
flowchart LR
    EB["EventBridge Scheduler<br/>every afternoon, IST"] --> L["Lambda: risk job"]
    OM["Open-Meteo forecast<br/>temp, dew point, cloud, wind"] --> L
    L --> R{"Frost rule<br/>(code, not AI)"}
    R -- "risk" --> BR["Amazon Bedrock<br/>writes the advisory<br/>from approved guidance"]
    BR --> PO["Amazon Polly<br/>voice note"]
    PO --> S3[("S3<br/>audio")]
    S3 --> SM["send_message()"]
    SM -- "real farmer" --> WA["WhatsApp via Twilio"]
    SM -- "demo farmer" --> DB[("DynamoDB")]
    WA -- "reply: done / not done" --> WH["Lambda: webhook"] --> DB
    AMP["Amplify site<br/>web demo + risk map"] --> DB
```

1. **EventBridge** runs a **Lambda** every afternoon (IST).
2. The Lambda pulls the night's hourly forecast for each registered farm from **Open-Meteo**: temperature, dew point, cloud cover and wind.
3. **The frost decision is made in code, never by the AI.** The rule combines a clear, calm, dry, cold night with the crop's critical temperature at its current growth stage. Crops are configuration (one row per crop and stage), not code.
4. If there is risk, **Amazon Bedrock** writes a short advisory. It may only use the approved guidance it is given (FAO manual, ICAR and state agricultural university advisories). It never invents doses or new practices.
5. **Amazon Polly** turns it into a voice note, stored in **S3**.
6. One `send_message()` function picks the channel: real farmers get it on **WhatsApp** through **Twilio**; demo farmers only get a database record.
7. The farmer replies **done / not done**. Twilio posts the reply to our webhook, which checks Twilio's signature and stores it in **DynamoDB**.
8. An **Amplify** site hosts the public judge demo and a small risk map.

Every alert carries a **"why this alert"** line, for example: _"Forecast minimum 1.2 °C, clear sky, wind 3 km/h. Mustard at flowering: critical temperature X °C."_

---

## Judge in 90 seconds _(planned)_

Our WhatsApp number is a Twilio trial sandbox: a phone only receives messages after it joins the sandbox. So the public web demo runs the **same flow** and never sends to any phone. Judges who want the real WhatsApp message can join the sandbox (see [WhatsApp integration](#whatsapp-integration-twilio-sandbox)).

1. Open the demo: `<Amplify URL — added when deployed>`
2. Click **"Try it as a Ganganagar farmer"**. This replays the real Jan 13, 2026 forecast.
3. Watch the alert arrive in a phone-style chat. Play the voice note and read the "why this alert" card.
4. Tap **done** or **not done**. The reply is stored like a real one.
5. Optional: **"Live tonight"** runs the rule on this week's real forecast.

---

## The science

| Source | What we use it for |
|---|---|
| [FAO, Frost Protection: fundamentals, practice and economics, Vol. 1](https://www.fao.org/4/y7223e/y7223e00.htm) and [Vol. 2](https://www.fao.org/4/y7231e/y7231e00.htm) | Frost physics, radiation frost conditions, minimum-temperature forecasting, critical temperatures, protection methods |
| [University of Florida FAWN Cold Protection Toolkit](https://fawn.ifas.ufl.edu/tools/coldp) | Reference design: alerts sent at a grower's chosen critical temperature |
| ICAR and state agricultural university advisories | Crop-specific actions and wording for Indian farmers _(citations added as the crop table is filled)_ |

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
| Amazon EventBridge Scheduler | Runs the frost check every evening at 17:30 IST | Live |
| AWS Lambda | Evening frost check, WhatsApp webhook, demo API | Live |
| Amazon API Gateway (HTTP API) | Demo API and Twilio webhook, throttled to 10 requests/s | Live |
| Amazon Polly | Hindi voice note (Kajal, neural) | Live |
| Amazon S3 | Voice notes, private, shared through short-lived signed links | Live |
| Amazon DynamoDB | Subscribers, every alert decision, farmer replies | Live |
| AWS Secrets Manager | Twilio credentials, never in the repo | Live |
| AWS Amplify | Public web demo | _planned_ |
| Amazon Bedrock | Optional: rewords the opening sentence only. Off while AWS completes account verification ("Operation not allowed"); the alert never depends on it (D-28, D-30) | Wired, off |

**Cost per farmer per season:** _to be calculated and added._

---

## Run it locally

The frost engine runs on its own, with no AWS account or WhatsApp. Python 3.12:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
cd backend && ../.venv/bin/python -m pytest -q && cd ..
.venv/bin/python scripts/replay.py
```

`scripts/replay.py` replays the Ganganagar night of Jan 13–14, 2026: it fetches what the forecast said a day ahead, runs the frost rule, and prints the decision, the "why this alert" line, and the station's recorded minimum. Use `--lat --lon --night --station --stage` for other nights.

### Deploy to AWS

Needs the AWS CLI (configured for ap-south-1), SAM CLI and Python 3.12. Twilio settings go into Secrets Manager first, as JSON with the keys from `.env.example`:

```bash
aws secretsmanager create-secret --region ap-south-1 --name paala/twilio --secret-string file://twilio.json
sam build -t infrastructure/template.yaml
sam deploy --stack-name paala-dev --region ap-south-1 --resolve-s3 --capabilities CAPABILITY_IAM \
  --parameter-overrides Stage=dev TwilioSecretArn=<secret ARN>
```

The outputs give `ApiUrl` (set it as `VITE_API_URL` for the web demo) and `WebhookUrl` (paste it into the Twilio sandbox settings). To send yourself the Ganganagar replay on WhatsApp, add your number to the subscribers table, join the sandbox, then:

```bash
aws lambda invoke --region ap-south-1 --function-name paala-dev-nightly \
  --cli-binary-format raw-in-base64-out --payload '{"scenario": "ganganagar-2026-01-13"}' out.json
```

The web demo works without any of this: with `VITE_API_URL` empty it uses a mock built by the same code (`frontend/scripts/export_mock.py`).

---

## WhatsApp integration (Twilio sandbox)

> **Status, stated plainly:** the WhatsApp path is built, deployed and tested in code (sending, signed webhook, reply parsing, template fallback), and the evening job runs on AWS. A live send from our Twilio trial account is refused with `21654: ContentSid Required`: Twilio's current trial only sends pre-approved templates, and creating templates needs a paid account. With an upgraded Twilio account (or Meta's Cloud API with an approved Utility template) no code changes are needed, only a template ID in Secrets Manager. The public web demo runs the same flow end to end, including the Hindi voice note.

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

- Voice calls for farmers without smartphones (Amazon Connect).
- More crops and regions through configuration, including hill districts (Darjeeling, Sikkim, the Northeast).
- More languages.

---

## Decisions and limitations

- The frost decision is deterministic code. The AI only writes the message.
- Forecasts cover a grid, not a single field. Low-lying fields can run colder than the forecast.
- The judge demo never sends to real phone numbers.

A full decision log lives in [`docs/DECISIONS.md`](docs/DECISIONS.md).

---

## AI tools used

- Claude Code (Anthropic) for research, planning and code assistance.

_Updated as the build continues._

---

## Team

_Names to be added._

---

## License

[MIT](LICENSE)
