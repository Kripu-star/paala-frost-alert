"""Load 360dialog sandbox keys from .env.local into AWS and point their webhooks at Paala.

.env.local lines read:
    D360_API_KEY=<key>                       default key (the first tester)
    D360_KEY_2=+91XXXXXXXXXX:<key>           one line per extra tester (D360_KEY_3, ...)

Updates the Secrets Manager secret (D360_API_KEY, D360_KEYS, D360_WEBHOOK_TOKEN),
registers the webhook URL for every key, and restarts the functions that cache
the secret. Never prints a key.

Usage (from the repo root): .venv/bin/python scripts/load_sandbox_keys.py
"""

from __future__ import annotations

import json
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from services import d360  # noqa: E402

REGION = "ap-south-1"
SECRET_ID = "paala/twilio"
STACK = "paala-dev"
FUNCTIONS = ("paala-dev-nightly", "paala-dev-d360-webhook", "paala-dev-whatsapp-webhook")


def read_env() -> tuple[str | None, dict[str, str]]:
    default, extra = None, {}
    for line in (ROOT / ".env.local").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("D360_API_KEY="):
            default = line.split("=", 1)[1].strip().strip("\"'")
        m = re.match(r"D360_KEY_\d+=\s*(\+\d{8,15})\s*:\s*(\S+)", line)
        if m:
            extra[m.group(1)] = m.group(2).strip("\"'")
    return default, extra


def main() -> None:
    default, extra = read_env()
    if not default and not extra:
        sys.exit("No D360 keys found in .env.local")
    sm = boto3.client("secretsmanager", region_name=REGION)
    values = json.loads(sm.get_secret_value(SecretId=SECRET_ID)["SecretString"])
    if default:
        values["D360_API_KEY"] = default
    keys = json.loads(values.get("D360_KEYS") or "{}")
    keys.update(extra)
    values["D360_KEYS"] = json.dumps(keys)
    values.setdefault("D360_WEBHOOK_TOKEN", secrets.token_urlsafe(24))
    sm.put_secret_value(SecretId=SECRET_ID, SecretString=json.dumps(values))

    outputs = boto3.client("cloudformation", region_name=REGION).describe_stacks(
        StackName=STACK)["Stacks"][0]["Outputs"]
    api = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "ApiUrl")
    url = f"{api}/webhook/d360?t={values['D360_WEBHOOK_TOKEN']}"
    for label, key in [("default", values.get("D360_API_KEY"))] + [(p[-4:], k) for p, k in keys.items()]:
        if not key:
            continue
        try:
            d360.set_webhook(url, key=key)
            print(f"webhook set for key {label}")
        except d360.D360Error as e:
            print(f"webhook FAILED for key {label}: {str(e)[:120]}")

    lam = boto3.client("lambda", region_name=REGION)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for fn in FUNCTIONS:
        lam.update_function_configuration(FunctionName=fn, Description=f"Sandbox keys loaded {stamp}")
    print(f"secret updated: {len(keys)} extra tester key(s); functions restarting")


if __name__ == "__main__":
    main()
