"""Classify snow quality from freezing level, temperature, wet-bulb and rain.

Open-Meteo snowfall is essentially precipitation × 0.7 cm/mm, so the implied
snow-to-liquid ratio is almost always about 7:1. That ratio is never used here.
Rain fields can also show small stray values at cold elevations; wet-bulb,
freezing level and model agreement take priority.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any, Iterable

from japow_forecast.resorts import ELEVATIONS, MODEL_LABELS, Resort, ResortConfig

# Liquid precipitation at mid-mountain over the 24 hours ending at 16:00.
# Below this, a cold day is existing snow, not fresh powder. This is an amount
# check only. The Open-Meteo snow-to-liquid ratio is not used.
FRESH_SNOW_MM = 3.0
FRESH_SNOW_MIN_HOURS = 18

QUALITY_ORDER = (
    "dry_powder",
    "medium_powder",
    "cold_dry",
    "dry_snow",
    "upper_dry_base_wet",
    "wet_snow",
    "rain_mix",
    "unknown",
)
QUALITY_LABEL = {
    "dry_powder": "Dry powder",
    "medium_powder": "Medium powder",
    "cold_dry": "Cold dry snow",
    "dry_snow": "Dry snow",
    "upper_dry_base_wet": "Dry above, wet below",
    "wet_snow": "Wet snow",
    "rain_mix": "Rain or mixed",
    "unknown": "Insufficient data",
}
QUALITY_HINT = {
    "dry_powder": "Mid and top are well below freezing, the freezing level is below the base, and at least 3 mm of precipitation fell at mid-mountain in the 24 hours ending at 16:00.",
    "medium_powder": "Still below freezing, but milder, and enough new precipitation fell for a fresh snow surface.",
    "cold_dry": "The mountain is cold and dry, but less than 3 mm of precipitation fell in the last 24 hours. This is existing cold snow, not fresh powder to ski.",
    "dry_snow": "The snow is still dry, but milder than cold powder, and little new precipitation fell in the last 24 hours.",
    "upper_dry_base_wet": "The upper mountain is still cold while the base is near or above freezing. Mid-mountain can be dry while the base is wet snow or mixed.",
    "wet_snow": "Wet-bulb temperature at skiing elevation is near 0°C, so the snow is wet and heavy.",
    "rain_mix": "There is a credible rain signal at this elevation, or the wet-bulb is above 0°C with precipitation.",
    "unknown": "This day does not have enough model data to classify.",
}
POWDER_QUALITIES = frozenset({"dry_powder", "medium_powder"})


@dataclass
class BandStats:
    elevation_m: float
    t_mean: float | None = None
    t_max: float | None = None
    tw_mean: float | None = None
    tw_max: float | None = None
    precip_mm: float | None = None
    rain_mm_raw: float | None = None
    rain_mm: float | None = None
    snowfall_cm: float | None = None
    hours: int = 0
    quality: str = "unknown"


@dataclass
class ModelDay:
    model: str
    freezing_level_m: float | None
    freezing_level_source: str
    bands: dict[str, BandStats]
    quality: str
    rain_risk: bool
    notes: list[str] = field(default_factory=list)
    fresh_snow_mm: float | None = None
    fresh_snow_hours: int = 0
    counted: bool = True
    duplicate_of: str | None = None


@dataclass
class ResortDay:
    resort_id: str
    day: date
    quality: str
    agreement: str
    models_used: int
    consensus_freezing_level_m: float | None
    bands: dict[str, BandStats]
    model_days: list[ModelDay]
    reasons: list[str]
    fresh_snow_mm: float | None = None
    duplicate_of: str | None = None


@dataclass
class ForecastReport:
    start: date
    end: date
    days: list[date]
    resort_days: dict[str, dict[date, ResortDay]]
    fetch_errors: list[str]
    data_ok: bool


def classify_forecast(
    config: ResortConfig,
    series: dict[str, dict[str, dict[str, dict[str, list[Any]]]]],
    times: list[str],
    start: date,
    end: date,
    fetch_errors: list[str] | None = None,
) -> ForecastReport:
    days = _date_range(start, end)
    resort_days: dict[str, dict[date, ResortDay]] = {}
    any_data = False
    for resort in config.resorts:
        resort_days[resort.id] = {}
        for day in days:
            result = classify_resort_day(config, resort, series.get(resort.id, {}), times, day)
            resort_days[resort.id][day] = result
            if result.quality != "unknown":
                any_data = True
    return ForecastReport(
        start=start,
        end=end,
        days=days,
        resort_days=resort_days,
        fetch_errors=list(fetch_errors or []),
        data_ok=any_data,
    )


def classify_resort_day(
    config: ResortConfig,
    resort: Resort,
    resort_series: dict[str, dict[str, dict[str, list[Any]]]],
    times: list[str],
    day: date,
) -> ResortDay:
    model_days: list[ModelDay] = []
    for model in config.models:
        model_day = _classify_model_day(config, resort, resort_series, times, day, model)
        if model_day is not None:
            model_days.append(model_day)

    if not model_days:
        empty_bands = {
            band: BandStats(elevation_m=resort.elevation(band)) for band in ELEVATIONS
        }
        return ResortDay(
            resort_id=resort.id,
            day=day,
            quality="unknown",
            agreement="0/0",
            models_used=0,
            consensus_freezing_level_m=None,
            bands=empty_bands,
            model_days=[],
            reasons=["No hourly forecast is available for this day."],
        )

    duplicate_of = mark_duplicate_best_match(model_days, resort_series, times, day)
    counted = [md for md in model_days if md.counted]
    if not counted:
        counted = model_days

    consensus_bands = {
        band: _median_band([md.bands[band] for md in counted], resort.elevation(band))
        for band in ELEVATIONS
    }
    fl_values = [md.freezing_level_m for md in counted if md.freezing_level_m is not None]
    consensus_fl = median(fl_values) if fl_values else None
    thermal = classify_from_bands(consensus_bands, consensus_fl, resort)
    fresh_values = [md.fresh_snow_mm for md in counted if md.fresh_snow_mm is not None]
    fresh_snow = float(median(fresh_values)) if fresh_values else None
    quality = apply_fresh_snow(thermal, fresh_snow)
    for band in ELEVATIONS:
        consensus_bands[band].quality = classify_band(consensus_bands[band])

    votes = [md.quality for md in counted]
    majority = _majority_quality(votes)
    # Keep the headline consistent with the median numbers shown in the report.
    # If that label matches no independent model, fall back to the majority vote.
    if votes.count(quality) == 0 and majority is not None:
        quality = majority
        # A majority powder vote still needs enough new snow on the consensus numbers.
        quality = apply_fresh_snow(quality, fresh_snow)
    agree = sum(1 for vote in votes if vote == quality)
    reasons = _reasons(
        consensus_bands,
        consensus_fl,
        resort,
        quality,
        model_days,
        fresh_snow,
        duplicate_of,
    )
    return ResortDay(
        resort_id=resort.id,
        day=day,
        quality=quality,
        agreement=f"{agree}/{len(counted)}",
        models_used=len(counted),
        consensus_freezing_level_m=consensus_fl,
        bands=consensus_bands,
        model_days=model_days,
        reasons=reasons,
        fresh_snow_mm=fresh_snow,
        duplicate_of=duplicate_of,
    )


def classify_from_bands(
    bands: dict[str, BandStats],
    freezing_level_m: float | None,
    resort: Resort,
) -> str:
    base, mid, top = bands["base"], bands["mid"], bands["top"]
    if mid.t_mean is None and mid.tw_mean is None:
        return "unknown"

    mid_q = classify_band(mid)
    top_q = classify_band(top)
    base_q = classify_band(base)

    if mid_q == "rain_mix" or top_q == "rain_mix":
        return "rain_mix"
    if mid_q == "wet_snow":
        if base_q in {"wet_snow", "rain_mix"} or _base_is_wet(base, freezing_level_m, resort):
            return "wet_snow"
        return "wet_snow"

    mountain_dry = mid_q in {"dry_powder", "medium_powder"} and top_q in {
        "dry_powder",
        "medium_powder",
        "unknown",
    }
    if mountain_dry and (
        base_q in {"wet_snow", "rain_mix"}
        or _base_is_wet(base, freezing_level_m, resort)
        or _freezing_between_base_and_mid(freezing_level_m, resort)
    ):
        return "upper_dry_base_wet"

    if mid_q == "dry_powder" and top_q in {"dry_powder", "unknown"}:
        freezing_below_base = (
            freezing_level_m is None or freezing_level_m < resort.base_m + 40
        )
        if freezing_below_base and not _base_is_wet(base, freezing_level_m, resort):
            return "dry_powder"
        return "medium_powder"

    if mid_q in {"dry_powder", "medium_powder"}:
        return "medium_powder"
    return mid_q


def classify_band(band: BandStats) -> str:
    if band.t_mean is None and band.tw_mean is None:
        return "unknown"
    if _band_rain_risk(band):
        return "rain_mix"
    tw = band.tw_mean
    t = band.t_mean
    tw_max = band.tw_max
    if (tw is not None and tw >= -1.5) or (t is not None and t >= -0.6):
        return "wet_snow"
    if tw_max is not None and tw_max >= -0.4 and (band.precip_mm or 0) >= 0.4:
        return "wet_snow"
    cold_enough = (t is not None and t <= -6.0) or (tw is not None and tw <= -5.0)
    still_dry = tw is None or tw <= -3.5
    if cold_enough and still_dry:
        return "dry_powder"
    return "medium_powder"


def estimate_freezing_level(
    elevations: dict[str, float],
    temps: dict[str, float | None],
) -> float | None:
    points = [
        (elevations[band], temps[band])
        for band in ELEVATIONS
        if temps.get(band) is not None
    ]
    if len(points) < 2:
        return None
    points.sort()
    if all(temp < 0 for _, temp in points):
        (z0, t0), (z1, t1) = points[0], points[1]
        lapse = (t1 - t0) / (z1 - z0) if z1 != z0 else -0.0065
        if lapse >= -0.0005:
            lapse = -0.0065
        return z0 + (0.0 - t0) / lapse
    if all(temp > 0 for _, temp in points):
        (z0, t0), (z1, t1) = points[-2], points[-1]
        lapse = (t1 - t0) / (z1 - z0) if z1 != z0 else -0.0065
        if abs(lapse) < 0.0005:
            lapse = -0.0065
        return z1 + (0.0 - t1) / lapse
    for (z0, t0), (z1, t1) in zip(points, points[1:]):
        if t0 == 0:
            return z0
        if (t0 < 0 <= t1) or (t1 < 0 <= t0):
            if t1 == t0:
                return z0
            return z0 + (0.0 - t0) * (z1 - z0) / (t1 - t0)
    return None


def plausible_model_freezing_level(
    model_fl: float | None,
    estimated_fl: float | None,
    temps: dict[str, float | None],
) -> bool:
    if model_fl is None:
        return False
    if model_fl < -800 or model_fl > 6000:
        return False
    # GFS often reports 0 m even when the mountain is well below freezing.
    if abs(model_fl) < 1.0:
        base_t = temps.get("base")
        if base_t is not None and base_t <= -2.0:
            return False
        if estimated_fl is not None and estimated_fl > 200:
            return False
    if estimated_fl is not None and abs(model_fl - estimated_fl) > 1800:
        return False
    return True


def filtered_rain_mm(
    rain: float | None,
    precip: float | None,
    wet_bulb: float | None,
    temperature: float | None,
) -> float:
    rain_val = float(rain or 0.0)
    precip_val = float(precip or 0.0)
    if rain_val <= 0:
        return 0.0
    # Prefer wet-bulb: stray rain is common while Tw is clearly below freezing.
    if wet_bulb is not None and wet_bulb < -1.5 and (temperature is None or temperature < 0.4):
        return 0.0
    if wet_bulb is not None and wet_bulb < -1.0 and rain_val < 0.3:
        return 0.0
    if temperature is not None and temperature <= -2.0 and rain_val < 0.5:
        return 0.0
    if precip_val > 0 and rain_val > precip_val + 0.2:
        rain_val = precip_val
    return rain_val


def _classify_model_day(
    config: ResortConfig,
    resort: Resort,
    resort_series: dict[str, dict[str, dict[str, list[Any]]]],
    times: list[str],
    day: date,
    model: str,
) -> ModelDay | None:
    bands: dict[str, BandStats] = {}
    temps: dict[str, float | None] = {}
    model_fl_samples: list[float] = []
    any_hours = False
    for band_name in ELEVATIONS:
        hourly = (resort_series.get(band_name) or {}).get(model) or {}
        stats = _daytime_stats(
            hourly,
            times,
            day,
            config.daytime_start,
            config.daytime_end,
            resort.elevation(band_name),
        )
        bands[band_name] = stats
        temps[band_name] = stats.t_mean
        if stats.hours:
            any_hours = True
        model_fl_samples.extend(
            _daytime_values(
                hourly.get("freezing_level_height") or [],
                times,
                day,
                config.daytime_start,
                config.daytime_end,
            )
        )
    if not any_hours:
        return None

    estimated = estimate_freezing_level(
        {band: resort.elevation(band) for band in ELEVATIONS},
        temps,
    )
    model_fl = median(model_fl_samples) if model_fl_samples else None
    if plausible_model_freezing_level(model_fl, estimated, temps):
        freezing_level = model_fl
        source = "model"
    else:
        freezing_level = estimated
        source = "estimated" if estimated is not None else "missing"

    for band in bands.values():
        band.quality = classify_band(band)
    thermal = classify_from_bands(bands, freezing_level, resort)
    mid_hourly = (resort_series.get("mid") or {}).get(model) or {}
    fresh_snow, fresh_hours = fresh_snow_mm(
        mid_hourly.get("precipitation") or [],
        times,
        day,
        config.daytime_end,
    )
    quality = apply_fresh_snow(thermal, fresh_snow)
    rain_risk = any(_band_rain_risk(bands[band]) for band in ELEVATIONS)
    notes = []
    if source == "estimated":
        notes.append("This model has no reliable freezing level, so it is estimated from the three elevation temperatures.")
    if thermal in POWDER_QUALITIES and quality not in POWDER_QUALITIES:
        notes.append(
            "Temperatures support powder, but mid-mountain precipitation in the 24 hours ending at 16:00 is below 3 mm, so this is not called fresh powder."
        )
    return ModelDay(
        model=model,
        freezing_level_m=freezing_level,
        freezing_level_source=source,
        bands=bands,
        quality=quality,
        rain_risk=rain_risk,
        notes=notes,
        fresh_snow_mm=fresh_snow,
        fresh_snow_hours=fresh_hours,
    )


def _daytime_stats(
    hourly: dict[str, list[Any]],
    times: list[str],
    day: date,
    hour_start: int,
    hour_end: int,
    elevation_m: float,
) -> BandStats:
    idxs = _daytime_indices(times, day, hour_start, hour_end)
    if not idxs or not hourly:
        return BandStats(elevation_m=elevation_m)

    temps = _pick(hourly.get("temperature_2m"), idxs)
    tws = _pick(hourly.get("wet_bulb_temperature_2m"), idxs)
    precips = _pick(hourly.get("precipitation"), idxs)
    rains = _pick(hourly.get("rain"), idxs)
    snows = _pick(hourly.get("snowfall"), idxs)

    rain_raw = 0.0
    rain_filt = 0.0
    precip_sum = 0.0
    snow_sum = 0.0
    n = 0
    for i, idx in enumerate(idxs):
        t = temps[i] if i < len(temps) else None
        tw = tws[i] if i < len(tws) else None
        precip = precips[i] if i < len(precips) else None
        rain = rains[i] if i < len(rains) else None
        snow = snows[i] if i < len(snows) else None
        if t is None and tw is None and precip is None:
            continue
        n += 1
        precip_sum += float(precip or 0.0)
        snow_sum += float(snow or 0.0)
        rain_raw += float(rain or 0.0)
        rain_filt += filtered_rain_mm(rain, precip, tw, t)

    return BandStats(
        elevation_m=elevation_m,
        t_mean=_mean(temps),
        t_max=_max(temps),
        tw_mean=_mean(tws),
        tw_max=_max(tws),
        precip_mm=round(precip_sum, 2) if n else None,
        rain_mm_raw=round(rain_raw, 2) if n else None,
        rain_mm=round(rain_filt, 2) if n else None,
        snowfall_cm=round(snow_sum, 2) if n else None,
        hours=n,
    )


def _median_band(bands: list[BandStats], elevation_m: float) -> BandStats:
    def med(attr: str) -> float | None:
        values = [getattr(band, attr) for band in bands if getattr(band, attr) is not None]
        return float(median(values)) if values else None

    hours = max((band.hours for band in bands), default=0)
    return BandStats(
        elevation_m=elevation_m,
        t_mean=med("t_mean"),
        t_max=med("t_max"),
        tw_mean=med("tw_mean"),
        tw_max=med("tw_max"),
        precip_mm=med("precip_mm"),
        rain_mm_raw=med("rain_mm_raw"),
        rain_mm=med("rain_mm"),
        snowfall_cm=med("snowfall_cm"),
        hours=hours,
    )


def _band_rain_risk(band: BandStats) -> bool:
    rain = band.rain_mm or 0.0
    precip = band.precip_mm or 0.0
    tw_max = band.tw_max
    tw_mean = band.tw_mean
    t_max = band.t_max
    if rain >= 0.4 and (
        (tw_max is not None and tw_max >= -1.0) or (t_max is not None and t_max >= 0.5)
    ):
        return True
    if precip >= 0.4 and tw_mean is not None and tw_mean >= 0.2:
        return True
    if precip >= 0.5 and t_max is not None and t_max >= 1.5 and (tw_mean or -9) >= -0.5:
        return True
    return False


def _base_is_wet(
    base: BandStats, freezing_level_m: float | None, resort: Resort
) -> bool:
    if base.quality in {"wet_snow", "rain_mix"}:
        return True
    if base.t_mean is not None and base.t_mean >= 0.3:
        return True
    if base.tw_mean is not None and base.tw_mean >= -0.8:
        return True
    if freezing_level_m is not None and freezing_level_m >= resort.base_m + 40:
        if base.t_mean is None or base.t_mean >= -1.0:
            return True
    return False


def _freezing_between_base_and_mid(
    freezing_level_m: float | None, resort: Resort
) -> bool:
    if freezing_level_m is None:
        return False
    return resort.base_m + 40 <= freezing_level_m <= resort.mid_m + 40


def apply_fresh_snow(quality: str, fresh_mm: float | None) -> str:
    """Keep a powder label only when enough new precipitation fell."""
    if quality not in POWDER_QUALITIES:
        return quality
    if fresh_mm is not None and fresh_mm >= FRESH_SNOW_MM:
        return quality
    return "cold_dry" if quality == "dry_powder" else "dry_snow"


def fresh_snow_mm(
    precipitation: list[Any],
    times: list[str],
    day: date,
    hour_end: int,
) -> tuple[float | None, int]:
    """Sum mid-mountain precipitation for the 24 hours ending at hour_end.

    Open-Meteo precipitation is the total for the preceding hour, so the hour
    stamped 16:00 covers 15:00-16:00. The window is the previous day 17:00
    through this day 16:00 when hour_end is 16.
    """
    end = datetime.fromisoformat(f"{day.isoformat()}T{hour_end:02d}:00")
    start = end - timedelta(hours=24)
    total = 0.0
    hours = 0
    for stamp, value in zip(times, precipitation):
        when = datetime.fromisoformat(stamp)
        if not (start < when <= end):
            continue
        if value is None:
            continue
        total += float(value)
        hours += 1
    if hours < FRESH_SNOW_MIN_HOURS:
        return None, hours
    return round(total, 2), hours


def mark_duplicate_best_match(
    model_days: list[ModelDay],
    resort_series: dict[str, dict[str, dict[str, list[Any]]]],
    times: list[str],
    day: date,
) -> str | None:
    """Drop Best Match from the vote when it copies another model that day."""
    best = next((md for md in model_days if md.model == "best_match"), None)
    if best is None:
        return None
    for other in model_days:
        if other.model == "best_match":
            continue
        if model_day_series_match(resort_series, "best_match", other.model, times, day):
            best.counted = False
            best.duplicate_of = other.model
            label = MODEL_LABELS.get(other.model, other.model)
            best.notes.append(
                f"Best Match matches {label} hour by hour on this day, so it is shown but not counted as a separate vote."
            )
            return other.model
    return None


def model_day_series_match(
    resort_series: dict[str, dict[str, dict[str, list[Any]]]],
    left: str,
    right: str,
    times: list[str],
    day: date,
) -> bool:
    left_hourly = (resort_series.get("mid") or {}).get(left) or {}
    right_hourly = (resort_series.get("mid") or {}).get(right) or {}
    compared = 0
    prefix = day.isoformat()
    for index, stamp in enumerate(times):
        if not stamp.startswith(prefix):
            continue
        pair = []
        for hourly in (left_hourly, right_hourly):
            temps = hourly.get("temperature_2m") or []
            precips = hourly.get("precipitation") or []
            temp = temps[index] if index < len(temps) else None
            precip = precips[index] if index < len(precips) else None
            pair.append((temp, precip))
        if any(value is None for item in pair for value in item):
            if pair[0] != pair[1]:
                return False
            continue
        compared += 1
        if abs(float(pair[0][0]) - float(pair[1][0])) > 1e-6:
            return False
        if abs(float(pair[0][1]) - float(pair[1][1])) > 1e-6:
            return False
    return compared >= 12


def _reasons(
    bands: dict[str, BandStats],
    freezing_level_m: float | None,
    resort: Resort,
    quality: str,
    model_days: list[ModelDay],
    fresh_snow_mm_value: float | None = None,
    duplicate_of: str | None = None,
) -> list[str]:
    mid, base, top = bands["mid"], bands["base"], bands["top"]
    reasons = [
        f"Consensus: {QUALITY_LABEL[quality]}. {QUALITY_HINT[quality]}",
        (
            f"Daytime mid temperature {_fmt_temp(mid.t_mean)}, wet-bulb {_fmt_temp(mid.tw_mean)}; "
            f"top {_fmt_temp(top.t_mean)}, wet-bulb {_fmt_temp(top.tw_mean)}; "
            f"base {_fmt_temp(base.t_mean)}, wet-bulb {_fmt_temp(base.tw_mean)}."
        ),
    ]
    if freezing_level_m is None:
        reasons.append("Freezing level is missing.")
    else:
        reasons.append(
            f"Freezing level about {freezing_level_m:.0f} m "
            f"(base {resort.base_m:.0f} / mid {resort.mid_m:.0f} / top {resort.top_m:.0f} m)."
        )
    reasons.append(
        f"Median daytime precipitation: base {_fmt_mm(base.precip_mm)}, mid {_fmt_mm(mid.precip_mm)}, "
        f"top {_fmt_mm(top.precip_mm)}; filtered rain: base {_fmt_mm(base.rain_mm)}, "
        f"mid {_fmt_mm(mid.rain_mm)}, top {_fmt_mm(top.rain_mm)}."
    )
    if fresh_snow_mm_value is None:
        reasons.append(
            "New-snow window is incomplete, so a powder label is not used. "
            "The window is mid-mountain precipitation in the 24 hours ending at 16:00."
        )
    else:
        reasons.append(
            f"Mid-mountain precipitation in the 24 hours ending at 16:00: {fresh_snow_mm_value:.1f} mm. "
            f"Powder labels need at least {FRESH_SNOW_MM:.0f} mm. This amount check does not use the snow-to-liquid ratio."
        )
    votes = ", ".join(
        (
            f"{MODEL_LABELS.get(md.model, md.model)}={QUALITY_LABEL[md.quality]}"
            + (
                f" (same as {MODEL_LABELS.get(md.duplicate_of, md.duplicate_of)}, not counted)"
                if md.duplicate_of
                else ""
            )
        )
        for md in model_days
    )
    reasons.append(f"Model calls: {votes}.")
    if duplicate_of:
        reasons.append(
            f"Agreement counts independent models only. Best Match copied {MODEL_LABELS.get(duplicate_of, duplicate_of)} on this day."
        )
    reasons.append("Open-Meteo snow-to-liquid ratio is not used; it stays near 7:1 and cannot separate dry powder from wet snow.")
    return reasons


def _daytime_indices(
    times: list[str], day: date, hour_start: int, hour_end: int
) -> list[int]:
    prefix = day.isoformat()
    idxs = []
    for i, stamp in enumerate(times):
        if not stamp.startswith(prefix):
            continue
        hour = int(stamp[11:13])
        if hour_start <= hour <= hour_end:
            idxs.append(i)
    return idxs


def _daytime_values(
    values: list[Any],
    times: list[str],
    day: date,
    hour_start: int,
    hour_end: int,
) -> list[float]:
    out = []
    for idx in _daytime_indices(times, day, hour_start, hour_end):
        if idx < len(values) and values[idx] is not None:
            out.append(float(values[idx]))
    return out


def _pick(values: list[Any] | None, idxs: Iterable[int]) -> list[float | None]:
    if not values:
        return [None for _ in idxs]
    out: list[float | None] = []
    for idx in idxs:
        if idx >= len(values) or values[idx] is None:
            out.append(None)
        else:
            out.append(float(values[idx]))
    return out


def _mean(values: list[float | None]) -> float | None:
    nums = [v for v in values if v is not None]
    if not nums:
        return None
    return sum(nums) / len(nums)


def _max(values: list[float | None]) -> float | None:
    nums = [v for v in values if v is not None]
    return max(nums) if nums else None


def _date_range(start: date, end: date) -> list[date]:
    if end < start:
        raise ValueError("end date is before start date")
    days = []
    current = start
    while current <= end:
        days.append(current)
        current = date.fromordinal(current.toordinal() + 1)
    return days


def _majority_quality(votes: list[str]) -> str | None:
    if not votes:
        return None
    ranked = sorted(
        set(votes),
        key=lambda label: (-votes.count(label), QUALITY_ORDER.index(label)),
    )
    top = ranked[0]
    if len(ranked) > 1 and votes.count(ranked[0]) == votes.count(ranked[1]):
        # Tie: prefer the wetter call so rain/wet snow is not hidden.
        tied = [label for label in ranked if votes.count(label) == votes.count(top)]
        return max(tied, key=lambda label: QUALITY_ORDER.index(label))
    return top


def _fmt_temp(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}°C"


def _fmt_mm(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f} mm"


def parse_iso_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()
