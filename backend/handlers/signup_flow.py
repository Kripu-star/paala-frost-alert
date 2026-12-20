"""The missed-call sign-up flow behind /voice/incoming and /voice/signup.

State between menu steps travels in the signed query string (crop, stage,
attempt), so no session store is needed. The subscriber is written to
DynamoDB only at the end, keyed by phone, with a random 6-digit farmer_id.
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from services import signup as s
from services.crops import CropConfig, load_config
from services.messenger import (MessengerError, Recipient, phone_number, place_call,
                                voice_token_params)

IST = timezone(timedelta(hours=5, minutes=30))
CALLBACK_DELAY_S = 4  # let the farmer's own call end before we ring back
ROOT = Path(__file__).resolve().parents[1]
_CONFIG: CropConfig | None = None


def _config() -> CropConfig:
    global _CONFIG
    if _CONFIG is None:
        for p in (ROOT / "data", ROOT.parent / "data"):
            if (p / "crops.yaml").exists():
                _CONFIG = load_config(p / "crops.yaml")
                break
        else:
            _CONFIG = load_config()
    return _CONFIG


def _url(base: str, **query: str) -> str:
    return f"{base}/voice/signup?{urllib.parse.urlencode({**query, **voice_token_params()})}"


def _log(event: str, **fields) -> None:
    print(json.dumps({"event": event, **fields}, ensure_ascii=False))


# --- store -------------------------------------------------------------------

def _table():
    import boto3
    return boto3.resource("dynamodb").Table(os.environ["SUBSCRIBERS_TABLE"])


def _id_taken(table, fid: str) -> bool:
    from boto3.dynamodb.conditions import Key
    return bool(table.query(IndexName="by_farmer_id",
                            KeyConditionExpression=Key("farmer_id").eq(fid),
                            Limit=1).get("Items"))


def _stage_dates(crop: str, stage: str) -> dict:
    from services.stage import estimate_sowing
    today = datetime.now(IST).date()
    sown = estimate_sowing(_config().crop(crop), stage, today)
    return {"stage_set_on": today.isoformat(), **({"sown_on": sown.isoformat()} if sown else {})}


def save_subscriber(phone: str, crop: str, stage: str, place: s.Place, table=None,
                    twilio_number: str = "") -> str:
    """Create or update the subscriber; a returning farmer keeps their Paala ID."""
    table = table or _table()
    existing = table.get_item(Key={"phone": phone}).get("Item") or {}
    fid = existing.get("farmer_id") or s.new_farmer_id(lambda f: _id_taken(table, f))
    table.put_item(Item={
        **existing,
        "phone": phone, "farmer_id": fid, "crop": crop, "stage": stage, "lang": "hi",
        # When they said it, and the sowing date it implies, so the stage moves on (D-36).
        **_stage_dates(crop, stage),
        "lat": str(round(place.lat, 4)), "lon": str(round(place.lon, 4)),
        "place": place.district, "state": place.state, "pin": place.pin,
        "channels": existing.get("channels") or "voice", "active": True,
        # The Twilio number that can call this farmer (trial: one assigned number per phone).
        **({"twilio_number": twilio_number} if twilio_number else {}),
        "source": existing.get("source") or "missed_call",
        "created_at": existing.get("created_at") or datetime.now(IST).strftime("%Y-%m-%dT%H:%M"),
    })
    return fid


# --- missed call -> call back ------------------------------------------------

def incoming(caller: str, invoke=None, called: str = "") -> str:
    """Reject the farmer's call as busy and queue the call-back, from the number they called."""
    try:
        phone = phone_number(caller)
    except ValueError:
        return s.reject_busy()
    try:
        if invoke is None:
            import boto3
            invoke = boto3.client("lambda").invoke
        invoke(FunctionName=os.environ["AWS_LAMBDA_FUNCTION_NAME"], InvocationType="Event",
               Payload=json.dumps({"callback": phone, "from": called}).encode())
        _log("missed_call", queued=True)
    except Exception as e:  # noqa: BLE001 - still decline the call
        _log("missed_call", queued=False, error=type(e).__name__)
    return s.reject_busy()


def call_back(phone: str, sleep=time.sleep, call=place_call, from_number: str = "") -> dict:
    sleep(CALLBACK_DELAY_S)
    base = os.environ["PUBLIC_API_URL"].rstrip("/")
    try:
        kw = {"from_number": from_number} if from_number else {}
        r = call(Recipient(phone, is_demo=False), _url(base, step="start"), **kw)
        _log("signup_call", sid=r.message_sid)
        return {"sid": r.message_sid}
    except MessengerError as e:
        _log("signup_call", error=str(e)[:200])
        return {"error": str(e)[:200]}


# --- menu --------------------------------------------------------------------

def step(base: str, query: dict, params: dict, lookup=s.lookup_pin, save=save_subscriber) -> str:
    """One step of the sign-up call. Returns TwiML."""
    cfg = _config()
    name = query.get("step", "start")
    digits = params.get("Digits")
    crop = query.get("crop", "")

    if name == "start" or (name == "crop" and not s.pick(list(cfg.crops), digits)):
        if len(cfg.crops) == 1:  # one crop configured: don't ask
            crop = next(iter(cfg.crops))
            keys, prompt = s.stage_menu(cfg, crop)
            intro = s.welcome(2) + " " if name == "start" else ""
            return s.gather(_url(base, step="stage", crop=crop), intro + prompt)
        keys, prompt = s.crop_menu(cfg)
        intro = s.welcome(3) + " " if name == "start" else ""
        return s.gather(_url(base, step="crop"), intro + prompt)

    if name == "crop":
        crop = s.pick(list(cfg.crops), digits)
        keys, prompt = s.stage_menu(cfg, crop)
        return s.gather(_url(base, step="stage", crop=crop), prompt)

    if crop not in cfg.crops:
        return s.finish(s.PIN_FAILED)
    keys, prompt = s.stage_menu(cfg, crop)

    if name == "stage":
        stage = s.pick(keys, digits)
        if not stage:
            return s.gather(_url(base, step="stage", crop=crop), prompt)
        return s.gather(_url(base, step="pin", crop=crop, stage=stage),
                        s.PIN_PROMPT, digits=6, timeout=15)

    if name == "pin":
        stage = query.get("stage", "")
        if stage not in keys:
            return s.finish(s.PIN_FAILED)
        attempt = int(query.get("attempt", "1") or 1)
        place = lookup((digits or "").strip())
        if not place:
            if attempt >= 2:
                return s.finish(s.PIN_FAILED)
            return s.gather(_url(base, step="pin", crop=crop, stage=stage, attempt="2"),
                            s.PIN_RETRY + " " + s.PIN_PROMPT, digits=6, timeout=15)
        # On the call-back Twilio placed, the farmer is the called party.
        fid = save(params.get("To", ""), crop, stage, place, twilio_number=params.get("From", ""))
        _log("signup_done", farmer_id=fid, district=place.district, crop=crop, stage=stage)
        return s.finish(s.done_text(cfg.crop(crop).names["hi"], place, fid))

    return s.finish(s.PIN_FAILED)
