"""Command-line interface for japow-forecast."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from japow_forecast.classify import classify_forecast, parse_iso_date
from japow_forecast.fetch import ForecastFetchError, fetch_forecasts, shanghai_timestamp
from japow_forecast.report import write_report
from japow_forecast.resorts import default_config_path, load_config


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        config = load_config(args.resorts)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"无法读取雪场配置：{exc}", file=sys.stderr)
        return 2

    start, end = _resolve_dates(args.start, args.end)
    out = Path(args.out)
    fetch = None
    fetch_errors: list[str] = []
    series = {resort.id: {} for resort in config.resorts}
    times: list[str] = []

    try:
        fetch = fetch_forecasts(config, start, end)
        series = fetch.series
        times = fetch.times
        fetch_errors = fetch.errors
        print(f"已获取 Open-Meteo 预报，抓取时间 {shanghai_timestamp(fetch.fetched_at_utc)}")
    except ForecastFetchError as exc:
        fetch_errors = [str(exc)]
        print(f"无法获取实时预报：{exc}", file=sys.stderr)

    report = classify_forecast(
        config, series, times, start, end, fetch_errors=fetch_errors
    )
    write_report(out, config, report, fetch)
    print(f"已写出 HTML 报告：{out}")
    if args.index:
        index_path = Path(args.index)
        if index_path.resolve() != out.resolve():
            write_report(index_path, config, report, fetch)
            print(f"已写出站点首页：{index_path}")

    if args.json_out:
        _write_json(Path(args.json_out), report, fetch)
        print(f"已写出 JSON：{args.json_out}")

    if not report.data_ok:
        print("报告已生成，但其中没有可用预报数字。", file=sys.stderr)
        return 1
    _print_summary(config, report)
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="根据 Open-Meteo 多模式预报，生成日本雪场雪质 HTML 报告。"
    )
    parser.add_argument("--start", help="开始日期 YYYY-MM-DD（日本日期）")
    parser.add_argument("--end", help="结束日期 YYYY-MM-DD（日本日期）")
    parser.add_argument(
        "--out",
        default="report.html",
        help="输出 HTML 路径，默认 report.html",
    )
    parser.add_argument(
        "--resorts",
        type=Path,
        default=default_config_path(),
        help="雪场配置 JSON，默认仓库内 resorts.json",
    )
    parser.add_argument("--json-out", help="可选：同时写出分类结果 JSON")
    parser.add_argument(
        "--index",
        nargs="?",
        const="index.html",
        help="同时把同一份报告写成站点首页，默认 index.html",
    )
    return parser.parse_args(argv)


def _resolve_dates(start_raw: str | None, end_raw: str | None) -> tuple[date, date]:
    today = datetime.now(ZoneInfo("Asia/Tokyo")).date()
    start = parse_iso_date(start_raw) if start_raw else today
    end = parse_iso_date(end_raw) if end_raw else start + timedelta(days=3)
    if end < start:
        raise SystemExit("结束日期不能早于开始日期")
    return start, end


def _print_summary(config, report) -> None:
    print("综合判断：")
    header = "雪场".ljust(8) + "".join(day.strftime("%m-%d").rjust(10) for day in report.days)
    print(header)
    from japow_forecast.classify import QUALITY_ZH

    for resort in config.resorts:
        cells = []
        for day in report.days:
            cells.append(QUALITY_ZH[report.resort_days[resort.id][day].quality].rjust(8))
        print(resort.name_zh.ljust(8) + "".join(f"{cell:>10}" for cell in cells))


def _write_json(path: Path, report, fetch) -> None:
    payload = {
        "start": report.start.isoformat(),
        "end": report.end.isoformat(),
        "data_ok": report.data_ok,
        "fetch_errors": report.fetch_errors,
        "fetched_at": shanghai_timestamp(fetch.fetched_at_utc) if fetch else None,
        "resorts": {},
    }
    for resort_id, days in report.resort_days.items():
        payload["resorts"][resort_id] = {}
        for day, item in days.items():
            payload["resorts"][resort_id][day.isoformat()] = {
                "quality": item.quality,
                "agreement": item.agreement,
                "freezing_level_m": item.consensus_freezing_level_m,
                "reasons": item.reasons,
            }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
