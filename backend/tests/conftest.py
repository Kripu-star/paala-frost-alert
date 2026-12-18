import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from services.crops import load_config  # noqa: E402
from services.forecast import HourlyPoint  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def config():
    return load_config()


@pytest.fixture(scope="session")
def mustard(config):
    return config.crop("mustard")


@pytest.fixture
def load_fixture():
    def _load(name: str) -> dict:
        return json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return _load


def make_night(min_temp: float, cloud: float = 10.0, wind: float = 3.0,
               start: datetime = datetime(2026, 1, 13, 18)) -> list[HourlyPoint]:
    """A 15-hour night (18:00 to 08:00) cooling linearly to `min_temp` at 07:00."""
    points = []
    for i in range(15):
        t = start + timedelta(hours=i)
        temp = min_temp + max(0, 13 - i) * 0.5  # coldest at i == 13 (07:00)
        if i == 14:
            temp = min_temp + 1.0
        points.append(HourlyPoint(t, temp, min_temp - 1.0, cloud, wind))
    return points


@pytest.fixture
def night():
    return make_night
