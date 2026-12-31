"""Load configurable resort coordinates and elevations."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_MODELS = ("best_match", "ecmwf_ifs", "gfs_seamless", "jma_seamless")
MODEL_LABELS = {
    "best_match": "Best Match",
    "ecmwf_ifs": "ECMWF IFS",
    "gfs_seamless": "GFS",
    "jma_seamless": "JMA",
}
ELEVATIONS = ("base", "mid", "top")
ELEVATION_LABELS = {"base": "山脚", "mid": "山腰", "top": "山顶"}


@dataclass(frozen=True)
class Resort:
    id: str
    name_zh: str
    name_en: str
    name_ja: str
    region: str
    lat: float
    lon: float
    base_m: float
    mid_m: float
    top_m: float
    source: str = ""

    def elevation(self, band: str) -> float:
        return {"base": self.base_m, "mid": self.mid_m, "top": self.top_m}[band]


@dataclass(frozen=True)
class ResortConfig:
    resorts: tuple[Resort, ...]
    models: tuple[str, ...]
    timezone: str
    daytime_start: int
    daytime_end: int
    path: Path


def default_config_path() -> Path:
    return Path(__file__).resolve().parent.parent / "resorts.json"


def load_config(path: Path | None = None) -> ResortConfig:
    config_path = Path(path) if path else default_config_path()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    hours = raw.get("daytime_hours") or [8, 16]
    resorts = tuple(_parse_resort(item) for item in raw["resorts"])
    if not resorts:
        raise ValueError(f"no resorts in {config_path}")
    models = tuple(raw.get("models") or DEFAULT_MODELS)
    return ResortConfig(
        resorts=resorts,
        models=models,
        timezone=raw.get("timezone") or "Asia/Tokyo",
        daytime_start=int(hours[0]),
        daytime_end=int(hours[1]),
        path=config_path,
    )


def _parse_resort(item: dict[str, Any]) -> Resort:
    return Resort(
        id=str(item["id"]),
        name_zh=str(item["name_zh"]),
        name_en=str(item.get("name_en") or item["id"]),
        name_ja=str(item.get("name_ja") or ""),
        region=str(item.get("region") or ""),
        lat=float(item["lat"]),
        lon=float(item["lon"]),
        base_m=float(item["base_m"]),
        mid_m=float(item["mid_m"]),
        top_m=float(item["top_m"]),
        source=str(item.get("source") or ""),
    )
