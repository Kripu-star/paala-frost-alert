"""Load the Twilio settings from AWS Secrets Manager into the environment.

The secret (JSON with the TWILIO_* keys) is named by TWILIO_SECRET_ARN. It is
read once per Lambda container. Locally, values already in the environment
(e.g. from .env.local) win and nothing is fetched.
"""

from __future__ import annotations

import json
import os

KEYS = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM",
        "TWILIO_ALERT_CONTENT_SID", "D360_API_KEY", "D360_WEBHOOK_TOKEN", "D360_KEYS", "VOICE_WEBHOOK_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET")


def load_twilio_env(client=None) -> None:
    arn = os.environ.get("TWILIO_SECRET_ARN")
    if not arn or os.environ.get("_PAALA_SECRETS_LOADED"):
        return
    if client is None:
        import boto3
        client = boto3.client("secretsmanager")
    values = json.loads(client.get_secret_value(SecretId=arn)["SecretString"])
    for k in KEYS:
        if values.get(k):
            os.environ[k] = values[k]
    os.environ["_PAALA_SECRETS_LOADED"] = "1"
