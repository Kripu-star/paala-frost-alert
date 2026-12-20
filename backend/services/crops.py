"""Load the crop configuration (data/crops.yaml) into typed objects."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "data" / "crops.yaml"


@dataclass(frozen=True)
class RuleParams:
    """Design parameters of the frost rule (see docs/DECISIONS.md D-24)."""

    air_margin_c: float
    max_cloud_cover_pct: float
    max_wind_speed_kmh: float
    night_start_hour: int
    night_end_hour: int


@dataclass(frozen=True)
class Stage:
    key: str
    label: dict[str, str]
    tc_warm: float
    tc_cold: float
    # Approximate days after sowing (start, end); None when not configured (D-36).
    days: tuple[int, int] | None = None


@dataclass(frozen=True)
class Action:
    id: str
    source: str
    text: dict[str, str]
    enabled: bool
    verbatim: bool = False
    safety: dict[str, str] | None = None


@dataclass(frozen=True)
class Crop:
    key: str
    names: dict[str, str]
    stages: dict[str, Stage]
    actions: tuple[Action, ...]
    threshold_source: str

    def stage(self, key: str) -> Stage:
        try:
            return self.stages[key]
        except KeyError:
            raise KeyError(f"Unknown stage {key!r} for crop {self.key!r}; "
                           f"known: {sorted(self.stages)}") from None

    def enabled_actions(self) -> tuple[Action, ...]:
        return tuple(a for a in self.actions if a.enabled)


@dataclass(frozen=True)
class CropConfig:
    rule: RuleParams
    crops: dict[str, Crop]
    sources: dict[str, dict[str, str]]

    def crop(self, key: str) -> Crop:
        try:
            return self.crops[key]
        except KeyError:
            raise KeyError(f"Unknown crop {key!r}; known: {sorted(self.crops)}") from None


def load_config(path: str | Path | None = None) -> CropConfig:
    """Read the crop config. Path order: argument, PAALA_CROPS_PATH, repo default."""
    path = Path(path or os.environ.get("PAALA_CROPS_PATH") or DEFAULT_CONFIG_PATH)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = raw["sources"]

    r = raw["rule"]
    rule = RuleParams(
        air_margin_c=float(r["air_margin_c"]),
        max_cloud_cover_pct=float(r["max_cloud_cover_pct"]),
        max_wind_speed_kmh=float(r["max_wind_speed_kmh"]),
        night_start_hour=int(r["night_start_hour"]),
        night_end_hour=int(r["night_end_hour"]),
    )

    crops: dict[str, Crop] = {}
    for key, c in raw["crops"].items():
        stages = {
            sk: Stage(sk, s["label"], float(s["tc_warm"]), float(s["tc_cold"]),
                      tuple(int(d) for d in s["days_after_sowing"]) if s.get("days_after_sowing") else None)
            for sk, s in c["stages"].items()
        }
        for s in stages.values():
            if s.tc_cold > s.tc_warm:
                raise ValueError(f"{key}.{s.key}: tc_cold must not be warmer than tc_warm")
        actions = tuple(
            Action(
                id=a["id"],
                source=a["source"],
                text=a["text"],
                enabled=bool(a["enabled"]),
                verbatim=bool(a.get("verbatim", False)),
                safety=a.get("safety"),
            )
            for a in c.get("actions", [])
        )
        cited = [c["threshold_source"]] + [a.source for a in actions]
        missing = [s for s in cited if s not in sources]
        if missing:
            raise ValueError(f"{key}: sources not defined in config: {missing}")
        crops[key] = Crop(key, c["names"], stages, actions, c["threshold_source"])

    return CropConfig(rule=rule, crops=crops, sources=sources)
