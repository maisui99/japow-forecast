"""Fetch multi-model Open-Meteo forecasts. No API key required."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from japow_forecast.resorts import ELEVATIONS, Resort, ResortConfig

API_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARS = (
    "temperature_2m",
    "wet_bulb_temperature_2m",
    "relative_humidity_2m",
    "freezing_level_height",
    "precipitation",
    "rain",
    "snowfall",
    "weather_code",
)
USER_AGENT = "japow-forecast/0.1 (https://github.com/maisui99/japow-forecast)"


class ForecastFetchError(RuntimeError):
    """Raised when live forecast data cannot be retrieved."""


@dataclass
class FetchResult:
    fetched_at_utc: datetime
    request_urls: list[str]
    # resort_id -> elevation band -> model -> hourly dict
    series: dict[str, dict[str, dict[str, dict[str, list[Any]]]]]
    times: list[str]
    errors: list[str]


def fetch_forecasts(
    config: ResortConfig,
    start: date,
    end: date,
    timeout: float = 60.0,
    retries: int = 3,
) -> FetchResult:
    """Fetch all resorts at base/mid/top. One HTTP request per elevation band."""
    series: dict[str, dict[str, dict[str, dict[str, list[Any]]]]] = {
        resort.id: {band: {} for band in ELEVATIONS} for resort in config.resorts
    }
    urls: list[str] = []
    errors: list[str] = []
    times: list[str] = []

    for band in ELEVATIONS:
        url = _build_url(config, band, start, end)
        urls.append(url)
        try:
            payload = _get_json(url, timeout=timeout, retries=retries)
        except ForecastFetchError as exc:
            errors.append(f"{band}: {exc}")
            continue
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(config.resorts):
            errors.append(
                f"{band}: expected {len(config.resorts)} locations, got {len(locations)}"
            )
            continue
        for resort, location in zip(config.resorts, locations):
            hourly = location.get("hourly") or {}
            loc_times = hourly.get("time") or []
            if not times:
                times = list(loc_times)
            for model in config.models:
                series[resort.id][band][model] = _extract_model_hourly(
                    hourly, model, config.models
                )

    if not times and errors:
        raise ForecastFetchError("; ".join(errors))

    return FetchResult(
        fetched_at_utc=datetime.now(timezone.utc),
        request_urls=urls,
        series=series,
        times=times,
        errors=errors,
    )


def shanghai_timestamp(when: datetime) -> str:
    local = when.astimezone(ZoneInfo("Asia/Shanghai"))
    return local.strftime("%Y-%m-%d %H:%M Asia/Shanghai")


def _build_url(config: ResortConfig, band: str, start: date, end: date) -> str:
    params = {
        "latitude": ",".join(f"{r.lat:.4f}" for r in config.resorts),
        "longitude": ",".join(f"{r.lon:.4f}" for r in config.resorts),
        "elevation": ",".join(f"{r.elevation(band):.0f}" for r in config.resorts),
        "hourly": ",".join(HOURLY_VARS),
        "models": ",".join(config.models),
        "timezone": config.timezone,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "wind_speed_unit": "kmh",
    }
    return API_URL + "?" + urllib.parse.urlencode(params)


def _get_json(url: str, timeout: float, retries: int) -> Any:
    last_error: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            last_error = ForecastFetchError(f"HTTP {exc.code}: {body[:400]}")
            if exc.code < 500 and exc.code != 429:
                break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = ForecastFetchError(str(exc))
        if attempt < retries - 1:
            time.sleep(2 ** attempt)
    raise ForecastFetchError(str(last_error) if last_error else "unknown fetch error")


def _extract_model_hourly(
    hourly: dict[str, Any], model: str, models: tuple[str, ...]
) -> dict[str, list[Any]]:
    extracted: dict[str, list[Any]] = {}
    multi = len(models) > 1
    for var in HOURLY_VARS:
        key = f"{var}_{model}" if multi else var
        values = hourly.get(key)
        if values is None and not multi:
            values = hourly.get(f"{var}_{model}")
        extracted[var] = list(values) if values is not None else []
    return extracted
