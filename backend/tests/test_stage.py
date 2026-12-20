from datetime import date, datetime, timedelta, timezone

from handlers import nightly
from services import onboarding
from services.stage import estimate_sowing, refresh, stage_on

IST = timezone(timedelta(hours=5, minutes=30))


def test_stage_timings_cover_the_season(mustard):
    days = [mustard.stage(k).days for k in ("vegetative", "flowering", "pod")]
    assert days == [(0, 45), (45, 75), (75, 120)]


def test_reported_stage_implies_mid_stage_sowing(mustard):
    assert estimate_sowing(mustard, "flowering", date(2026, 1, 1)) == date(2026, 1, 1) - timedelta(days=60)
    assert estimate_sowing(mustard, "vegetative", date(2026, 1, 1)) == date(2025, 12, 10)


def test_stage_moves_on_with_the_days(mustard):
    sown = date(2025, 11, 1)
    assert stage_on(mustard, sown, date(2025, 11, 20)) == "vegetative"
    assert stage_on(mustard, sown, date(2025, 12, 20)) == "flowering"   # day 49
    assert stage_on(mustard, sown, date(2026, 1, 20)) == "pod"          # day 80
    assert stage_on(mustard, sown, date(2026, 4, 1)) == "pod"           # past the end: stays last


def test_seedling_in_december_is_flowering_in_january(mustard):
    sub = {"stage": "vegetative", "stage_set_on": "2025-12-10"}          # day 22 that day
    stage, moved = refresh(sub, mustard, date(2026, 1, 13))              # day 56
    assert (stage, moved) == ("flowering", True) and sub["sown_on"] == "2025-11-18"


def test_old_record_without_dates_gets_an_estimate(mustard):
    sub = {"stage": "pod", "created_at": "2026-12-20T14:00"}
    stage, moved = refresh(sub, mustard, date(2026, 12, 20))
    assert stage == "pod" and not moved and sub["sown_on"]


def test_farmer_correction_resets_the_estimate(config):
    f = {"phone": "+919800000001", "step": "stage", "lang": "hi", "crop": "mustard",
         "place": "x", "editing": True, "sown_on": "2025-01-01"}
    m = {"from": f["phone"], "id": "w", "type": "interactive", "text": "", "choice": "s_vegetative",
         "location": None}
    f2, _, _ = onboarding.handle(f, m, config, lambda f: None, "2026-12-20T15:00",
                                 translator=lambda t, l: t)
    assert f2["stage"] == "vegetative" and f2["stage_set_on"] == "2026-12-20"
    assert f2["sown_on"] == "2026-11-28"                                 # mid-seedling, not 2025


class Table:
    def __init__(self):
        self.updates = []

    def update_item(self, **kw):
        self.updates.append(kw)


def test_evening_job_advances_stage_and_notifies_once(monkeypatch, config):
    sent = []
    monkeypatch.setattr(nightly.telegram, "send", lambda body, post=None: sent.append(body) or "1")
    table = Table()
    sub = {"phone": "tg:1", "crop": "mustard", "stage": "vegetative", "lang": "en",
           "sown_on": "2025-11-01", "channels": "telegram"}
    now = datetime(2025, 12, 20, 17, 0, tzinfo=IST)                       # day 49: flowering
    nightly._advance_stage(sub, config, now, table)
    assert sub["stage"] == "flowering" and table.updates[0]["ExpressionAttributeValues"][":s"] == "flowering"
    assert "flowering" in sent[0]["text"]["body"].lower() and "change" in sent[0]["text"]["body"]
    nightly._advance_stage(sub, config, now, table)                      # same day again: nothing
    assert len(sent) == 1 and len(table.updates) == 1


def test_phone_line_farmer_is_updated_silently(monkeypatch, config):
    sent = []
    monkeypatch.setattr(nightly, "_send", lambda *a, **k: sent.append(1) or {})
    table = Table()
    sub = {"phone": "+919800000001", "crop": "mustard", "stage": "vegetative", "lang": "hi",
           "sown_on": "2025-11-01", "channels": "voice"}
    nightly._advance_stage(sub, config, datetime(2025, 12, 20, 17, 0, tzinfo=IST), table)
    assert sub["stage"] == "flowering" and table.updates and sent == []
