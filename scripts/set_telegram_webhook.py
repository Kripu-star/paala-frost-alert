"""Connect the Telegram bot to Paala on AWS.

Reads TELEGRAM_BOT_TOKEN from .env.local, stores it (and a random webhook
secret) in the Secrets Manager secret, registers the stack's /webhook/telegram
URL with Telegram's setWebhook, and sets the bot's command menu. Never prints
the token.

Usage (from the repo root): .venv/bin/python scripts/set_telegram_webhook.py
"""

from __future__ import annotations

import json
import secrets
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
REGION, SECRET_ID, STACK = "ap-south-1", "paala/twilio", "paala-dev"
FUNCTIONS = ("paala-dev-telegram", "paala-dev-nightly")


def tg(token: str, method: str, payload: dict) -> dict:
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
                                 data=json.dumps(payload, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def main() -> None:
    token = next((l.split("=", 1)[1].strip().strip("\"'") for l in
                  (ROOT / ".env.local").read_text().splitlines()
                  if l.startswith("TELEGRAM_BOT_TOKEN=")), None)
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN not found in .env.local")
    sm = boto3.client("secretsmanager", region_name=REGION)
    values = json.loads(sm.get_secret_value(SecretId=SECRET_ID)["SecretString"])
    values["TELEGRAM_BOT_TOKEN"] = token
    values.setdefault("TELEGRAM_WEBHOOK_SECRET", secrets.token_urlsafe(32))
    sm.put_secret_value(SecretId=SECRET_ID, SecretString=json.dumps(values))

    outputs = boto3.client("cloudformation", region_name=REGION).describe_stacks(
        StackName=STACK)["Stacks"][0]["Outputs"]
    url = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "TelegramWebhookUrl")
    r = tg(token, "setWebhook", {"url": url, "secret_token": values["TELEGRAM_WEBHOOK_SECRET"],
                                 "allowed_updates": ["message", "callback_query"],
                                 "drop_pending_updates": True})
    print("setWebhook:", r.get("ok"), r.get("description", ""))
    tg(token, "setMyCommands", {"commands": [
        {"command": "start", "description": "Set up frost alerts / पाला चेतावनी शुरू करें"},
        {"command": "demo", "description": "See a real frost-night alert (13 Jan 2026)"},
    ]})
    tg(token, "setMyDescription", {"description":
        "Paala Sahayak: frost-night alerts for farmers, the evening before. Built on AWS. "
        "Farmers use the phone call and WhatsApp; this bot is the open test line. Press Start, "
        "or send /demo to see a real alert."})
    lam = boto3.client("lambda", region_name=REGION)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for fn in FUNCTIONS:
        lam.update_function_configuration(FunctionName=fn, Description=f"Telegram secret loaded {stamp}")
    print("secret updated, commands set, functions restarting")


if __name__ == "__main__":
    main()
