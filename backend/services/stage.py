"""Keep the crop stage up to date (D-36).

A farmer tells us the stage once ("flowering"), but mustard moves from seedling
to flowering to pods over a few weeks, and each stage has its own critical
temperature. So when the farmer names a stage we estimate the sowing date,
assuming they are midway through that stage, and each evening work out
today's stage from the days since sowing (data/crops.yaml days_after_sowing).
The farmer can correct it at any time; a new answer resets the estimate.
"""

from __future__ import annotations

from datetime import date, timedelta

from .crops import Crop


def estimate_sowing(crop: Crop, stage_key: str, on: date) -> date | None:
    """Sowing date implied by `stage_key` reported on `on` (midway through the stage)."""
    days = crop.stage(stage_key).days
    if not days:
        return None
    return on - timedelta(days=(days[0] + days[1]) // 2)


def stage_on(crop: Crop, sown_on: date, today: date) -> str | None:
    """The configured stage for `today`, or None if timings aren't configured.

    Before the first stage starts it's the first stage; after the last ends it stays
    the last (the crop is ripening, and frost alerts stop mattering soon after)."""
    timed = [(s.days, k) for k, s in crop.stages.items() if s.days]
    if not timed:
        return None
    das = (today - sown_on).days
    for (start, end), key in sorted(timed):
        if start <= das < end:
            return key
    return min(timed)[1] if das < min(timed)[0][0] else max(timed)[1]


def refresh(sub: dict, crop: Crop, today: date) -> tuple[str, bool]:
    """(today's stage, whether it moved on) for a subscriber record.

    Records without a sowing estimate get one from their stage and the date they
    gave it (or joined); the caller stores the updated `sown_on`."""
    stage = sub.get("stage", "")
    if stage not in crop.stages:
        return stage, False
    sown = sub.get("sown_on")
    if not sown:
        said_on = (sub.get("stage_set_on") or sub.get("subscribed_at") or sub.get("created_at")
                   or today.isoformat())[:10]
        estimate = estimate_sowing(crop, stage, date.fromisoformat(said_on))
        if estimate is None:
            return stage, False
        sub["sown_on"] = sown = estimate.isoformat()
    now_stage = stage_on(crop, date.fromisoformat(sown), today) or stage
    return now_stage, now_stage != stage
