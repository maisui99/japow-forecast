"""Command-line interface for japow-forecast."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from japow_forecast.classify import QUALITY_LABEL, classify_forecast, parse_iso_date
from japow_forecast.fetch import ForecastFetchError, fetch_forecasts, japan_timestamp
from japow_forecast.report import write_report
from japow_forecast.resorts import default_config_path, load_config


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        config = load_config(args.resorts)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Could not read resort config: {exc}", file=sys.stderr)
        return 2

    start, end = _resolve_dates(args.start, args.end)
    out = Path(args.out)
    fetch = None
    fetch_errors: list[str] = []
    series = {resort.id: {} for resort in config.resorts}
    times: list[str] = []

    try:
        # One extra day so the 24-hour new-snow window for the first forecast day is complete.
        fetch = fetch_forecasts(config, start - timedelta(days=1), end)
        series = fetch.series
        times = fetch.times
        fetch_errors = fetch.errors
        print(f"Fetched Open-Meteo forecast at {japan_timestamp(fetch.fetched_at_utc)}")
    except ForecastFetchError as exc:
        fetch_errors = [str(exc)]
        print(f"Could not fetch the live forecast: {exc}", file=sys.stderr)

    report = classify_forecast(
        config, series, times, start, end, fetch_errors=fetch_errors
    )
    write_report(out, config, report, fetch)
    print(f"Wrote HTML report: {out}")
    if args.index:
        index_path = Path(args.index)
        if index_path.resolve() != out.resolve():
            write_report(index_path, config, report, fetch)
            print(f"Wrote site homepage: {index_path}")

    if args.json_out:
        _write_json(Path(args.json_out), report, fetch)
        print(f"Wrote JSON: {args.json_out}")

    if fetch_errors:
        print(
            "The report was written, but at least one elevation request failed. Do not treat it as a complete forecast.",
            file=sys.stderr,
        )
        return 1
    if not report.data_ok:
        print("The report was written, but it contains no usable forecast numbers.", file=sys.stderr)
        return 1
    _print_summary(config, report)
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch Open-Meteo multi-model forecasts and write a snow-quality HTML report for Japanese ski resorts."
    )
    parser.add_argument("--start", help="Start date YYYY-MM-DD (Japan date)")
    parser.add_argument("--end", help="End date YYYY-MM-DD (Japan date)")
    parser.add_argument(
        "--out",
        default="report.html",
        help="Output HTML path. Default: report.html",
    )
    parser.add_argument(
        "--resorts",
        type=Path,
        default=default_config_path(),
        help="Resort config JSON. Default: resorts.json in this repository",
    )
    parser.add_argument("--json-out", help="Also write the classification result as JSON")
    parser.add_argument(
        "--index",
        nargs="?",
        const="index.html",
        help="Also write the same report as the site homepage. Default path: index.html",
    )
    return parser.parse_args(argv)


def _resolve_dates(start_raw: str | None, end_raw: str | None) -> tuple[date, date]:
    today = datetime.now(ZoneInfo("Asia/Tokyo")).date()
    start = parse_iso_date(start_raw) if start_raw else today
    end = parse_iso_date(end_raw) if end_raw else start + timedelta(days=3)
    if end < start:
        raise SystemExit("End date cannot be before the start date")
    return start, end


def _print_summary(config, report) -> None:
    print("Consensus:")
    header = "Resort".ljust(22) + "".join(day.strftime("%m-%d").rjust(22) for day in report.days)
    print(header)
    for resort in config.resorts:
        cells = []
        for day in report.days:
            cells.append(QUALITY_LABEL[report.resort_days[resort.id][day].quality].rjust(22))
        print(resort.name_en.ljust(22) + "".join(cells))


def _write_json(path: Path, report, fetch) -> None:
    payload = {
        "start": report.start.isoformat(),
        "end": report.end.isoformat(),
        "data_ok": report.data_ok,
        "fetch_errors": report.fetch_errors,
        "fetched_at": japan_timestamp(fetch.fetched_at_utc) if fetch else None,
        "resorts": {},
    }
    for resort_id, days in report.resort_days.items():
        payload["resorts"][resort_id] = {}
        for day, item in days.items():
            payload["resorts"][resort_id][day.isoformat()] = {
                "quality": item.quality,
                "quality_label": QUALITY_LABEL[item.quality],
                "agreement": item.agreement,
                "models_used": item.models_used,
                "fresh_snow_mm": item.fresh_snow_mm,
                "duplicate_of": item.duplicate_of,
                "freezing_level_m": item.consensus_freezing_level_m,
                "reasons": item.reasons,
            }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
