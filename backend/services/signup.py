"""Missed-call sign-up: Paala IDs, PIN code lookup and the Hindi voice menus.

A farmer gives a missed call; Paala calls back and asks, on the keypad, the
crop (when more than one is configured), its growth stage and the village PIN
code. The farmer is saved under a random 6-digit Paala ID, which the call reads
out so they can quote it to a KVK or a dealer.

Standard library only, like the rest of the backend.
"""

from __future__ import annotations

import json
import secrets
import urllib.parse
import urllib.request
from dataclasses import dataclass
from xml.sax.saxutils import escape

from services.crops import CropConfig

VOICE = 'language="hi-IN" voice="Polly.Aditi"'
PIN_API = "https://api.postalpincode.in/pincode/{pin}"
GEO_API = "https://geocoding-api.open-meteo.com/v1/search"
# OpenStreetMap's geocoder finds a PIN directly. Its usage policy allows about one
# request a second with an identifying User-Agent: fine for sign-ups, which are rare.
OSM_API = "https://nominatim.openstreetmap.org/search"


# --- Paala ID ----------------------------------------------------------------

def _is_easy_to_mistake(fid: str) -> bool:
    """All one digit, or a plain run up or down: too easy to type by accident."""
    steps = {int(b) - int(a) for a, b in zip(fid, fid[1:])}
    return len(set(fid)) == 1 or steps in ({1}, {-1})


def new_farmer_id(taken=lambda fid: False, rand=secrets.randbelow) -> str:
    """A random 6-digit ID, not starting with 0, not derived from the phone."""
    for _ in range(50):
        fid = str(100000 + rand(900000))
        if not _is_easy_to_mistake(fid) and not taken(fid):
            return fid
    raise RuntimeError("Could not find a free Paala ID")


HINDI_DIGITS = ("शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ")


def spoken_digits(fid: str) -> str:
    """'482715' -> 'चार, आठ, दो, सात, एक, पाँच': Hindi words, because the Hindi voice
    reads bare digits in a mix of English and Hindi."""
    return ", ".join(HINDI_DIGITS[int(d)] if d.isdigit() else d for d in fid)


# --- PIN code -> place -------------------------------------------------------

@dataclass(frozen=True)
class Place:
    pin: str
    district: str
    state: str
    lat: float
    lon: float


def _get_json(url: str, timeout: float = 6) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "paala-frost-alert"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _norm(text: str | None) -> str:
    return "".join(ch for ch in (text or "").lower() if ch.isalpha())


def _candidates(offices: list[dict]) -> list[str]:
    """Names to try, most useful first: the district (often named differently in
    the geocoder, e.g. 'Ganganagar' vs 'Sri Ganganagar'), the postal division and
    block, then a few post office names."""
    first = offices[0]
    names = [first.get("District"), first.get("Division"), first.get("Block")]
    names += [o.get("Name") for o in offices[:4]]
    seen, out = set(), []
    for n in names:
        if n and n not in ("NA", "") and _norm(n) not in seen:
            seen.add(_norm(n))
            out.append(n)
    return out[:5]


def _osm_pin(pin: str, get_json) -> tuple[float, float, str, str] | None:
    """(lat, lon, state, district) for a PIN from OpenStreetMap, or None."""
    query = urllib.parse.urlencode({"postalcode": pin, "countrycodes": "in", "format": "jsonv2",
                                    "addressdetails": 1, "limit": 1})
    found = get_json(f"{OSM_API}?{query}") or []
    if not found:
        return None
    r, addr = found[0], found[0].get("address") or {}
    district = addr.get("state_district") or addr.get("county") or addr.get("city") or ""
    return float(r["lat"]), float(r["lon"]), addr.get("state", ""), district


def lookup_pin(pin: str, get_json=_get_json) -> Place | None:
    """Where a PIN code is, for the farmer's forecast.

    1. India Post names the PIN's district and state (the reference).
    2. OpenStreetMap places the PIN itself; kept if its state agrees.
    3. Else Open-Meteo's place search, by district and other postal names.
    Only a place in the PIN's own state is accepted: a wrong match would send the
    farmer another region's forecast, so it is better to ask again. Returns None
    when nothing matches or the services fail.
    """
    if not (len(pin) == 6 and pin.isdigit() and pin[0] != "0"):
        return None
    try:
        post = get_json(PIN_API.format(pin=pin))
        offices = (post[0] or {}).get("PostOffice") or []
    except Exception:  # noqa: BLE001
        offices = []
    district = offices[0]["District"] if offices else ""
    state = offices[0]["State"] if offices else ""

    try:
        osm = _osm_pin(pin, get_json)
    except Exception:  # noqa: BLE001
        osm = None
    if osm and (not state or _norm(osm[2]) == _norm(state)):
        lat, lon, osm_state, osm_district = osm
        return Place(pin, district or osm_district, state or osm_state, lat, lon)
    if not offices:
        return None

    try:
        for name in _candidates(offices):
            query = urllib.parse.urlencode({"name": name, "count": 10, "countryCode": "IN"})
            results = (get_json(f"{GEO_API}?{query}") or {}).get("results") or []
            in_state = [r for r in results if _norm(r.get("admin1")) == _norm(state)]
            if in_state:
                # The district's own entry or its biggest town.
                best = max(in_state, key=lambda r: (_norm(district) in _norm(r.get("admin2")),
                                                    r.get("population") or 0))
                return Place(pin, district, state, float(best["latitude"]), float(best["longitude"]))
    except Exception:  # noqa: BLE001 - a failed lookup just means "ask again"
        return None
    return None


# --- Voice menus (TwiML) -----------------------------------------------------

def say(text: str) -> str:
    return f"<Say {VOICE}>{escape(text)}</Say>"


def _attr(url: str) -> str:
    return escape(url, {'"': "&quot;"})


def gather(action: str, prompt: str, digits: int = 1, timeout: int = 8) -> str:
    """Ask once; if nothing is pressed, ask once more, then say goodbye."""
    finish = ' finishOnKey="#"' if digits > 1 else ""
    g = (f'<Gather numDigits="{digits}" timeout="{timeout}"{finish} '
         f'action="{_attr(action)}" method="POST">{say(prompt)}</Gather>')
    return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
            f"{g}{g}{say('कोई बटन नहीं दबाया गया। बाद में फिर मिस्ड कॉल दें।')}<Hangup/></Response>")


def finish(text: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{say(text)}<Hangup/></Response>'


def reject_busy() -> str:
    """Decline the missed call so the farmer is not charged for it."""
    return '<?xml version="1.0" encoding="UTF-8"?><Response><Reject reason="busy"/></Response>'


def crop_menu(cfg: CropConfig) -> tuple[list[str], str]:
    keys = list(cfg.crops)
    prompt = " ".join(f"{cfg.crops[k].names['hi']} के लिए {i} दबाएं।" for i, k in enumerate(keys, 1))
    return keys, "आपकी फसल कौन सी है? " + prompt


def stage_menu(cfg: CropConfig, crop: str) -> tuple[list[str], str]:
    c = cfg.crop(crop)
    keys = list(c.stages)
    prompt = " ".join(f"{_spoken(c.stages[k].label['hi'])} के लिए {i} दबाएं।"
                      for i, k in enumerate(keys, 1))
    return keys, f"आपकी {c.names['hi']} अभी किस हालत में है? " + prompt


def _spoken(label: str) -> str:
    """'पौध / बढ़वार' -> 'पौध या बढ़वार': Polly would read the slash."""
    return " या ".join(part.strip() for part in label.split("/"))


def pick(keys: list[str], digits: str | None) -> str | None:
    d = (digits or "").strip()
    return keys[int(d) - 1] if d.isdigit() and 1 <= int(d) <= len(keys) else None


COUNT_HI = {2: "दो", 3: "तीन"}


def welcome(questions: int) -> str:
    return (f"नमस्ते, पाला चेतावनी सेवा में आपका स्वागत है। "
            f"{COUNT_HI.get(questions, questions)} छोटे सवालों से आपका पंजीकरण होगा।")
PIN_PROMPT = "अपने गाँव का छह अंकों का पिन कोड दबाएं, फिर हैश दबाएं।"
PIN_RETRY = "यह पिन कोड नहीं मिला। कृपया फिर से दबाएं।"
PIN_FAILED = "माफ़ कीजिए, पिन कोड नहीं मिला। बाद में फिर मिस्ड कॉल दें।"


def done_text(crop_name: str, place: Place, fid: str) -> str:
    return (f"आपका पंजीकरण हो गया। {place.district} में आपकी {crop_name} पर पाले का खतरा होने पर "
            f"हम शाम को आपको फ़ोन करेंगे। आपका पाला नंबर है: {spoken_digits(fid)}। "
            f"फिर से: {spoken_digits(fid)}। धन्यवाद।")
