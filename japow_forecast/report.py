"""Render a self-contained English HTML report."""

from __future__ import annotations

import html
import json
from datetime import date, datetime
from pathlib import Path

from japow_forecast.classify import (
    FRESH_SNOW_MM,
    QUALITY_HINT,
    QUALITY_LABEL,
    ForecastReport,
    ResortDay,
)
from japow_forecast.fetch import FetchResult, japan_timestamp
from japow_forecast.observations import OBSERVATIONS, SNAPSHOT_DATE, SNAPSHOT_SOURCE
from japow_forecast.resorts import ELEVATION_LABELS, ELEVATIONS, MODEL_LABELS, Resort, ResortConfig

QUALITY_CLASS = {
    "dry_powder": "q-dry",
    "medium_powder": "q-med",
    "cold_dry": "q-cold",
    "dry_snow": "q-settled",
    "upper_dry_base_wet": "q-split",
    "wet_snow": "q-wet",
    "rain_mix": "q-rain",
    "unknown": "q-unk",
}
QUALITY_SHORT = {
    "dry_powder": "Dry powder",
    "medium_powder": "Medium powder",
    "cold_dry": "Cold dry snow",
    "dry_snow": "Dry snow",
    "upper_dry_base_wet": "Dry above, wet below",
    "wet_snow": "Wet snow",
    "rain_mix": "Rain or mixed",
    "unknown": "No data",
}
LEGEND_KEYS = (
    "dry_powder",
    "medium_powder",
    "cold_dry",
    "dry_snow",
    "upper_dry_base_wet",
    "wet_snow",
    "rain_mix",
)


def write_report(
    path: Path,
    config: ResortConfig,
    report: ForecastReport,
    fetch: FetchResult | None,
    fetched_at: datetime | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        render_html(config, report, fetch, fetched_at=fetched_at),
        encoding="utf-8",
    )


def render_html(
    config: ResortConfig,
    report: ForecastReport,
    fetch: FetchResult | None,
    fetched_at: datetime | None = None,
) -> str:
    fetched = fetched_at or (fetch.fetched_at_utc if fetch else None)
    fetched_label = japan_timestamp(fetched) if fetched else "Not fetched"
    conclusion = build_conclusion(config, report)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Japan snow-quality forecast {report.start.isoformat()} – {report.end.isoformat()}</title>
<meta name="description" content="Snow-quality forecast for Japanese ski resorts: fresh dry powder, cold dry snow, medium powder, dry above and wet below, wet snow, and rain or mixed. Data from Open-Meteo multi-model forecasts.">
<meta property="og:title" content="Japan snow-quality forecast {report.start.isoformat()} – {report.end.isoformat()}">
<meta property="og:description" content="Multi-model snow-quality forecast for {len(config.resorts)} Japanese ski resorts. Powder labels require new snow, and agreement counts independent models only.">
<meta property="og:type" content="website">
<meta name="twitter:card" content="summary">
<style>
{_css()}
</style>
</head>
<body>
<a class="skip" href="#forecast">Skip to the forecast</a>
<main>
  <header class="hero">
    <p class="eyebrow">japow-forecast</p>
    <h1>Japan ski-resort snow-quality report</h1>
    <p class="window">{report.start.isoformat()} to {report.end.isoformat()} · Japan dates · daytime 08:00–16:00 JST</p>
    <p class="meta">Open-Meteo · Best Match, ECMWF IFS, GFS, JMA · fetched {html.escape(fetched_label)}</p>
  </header>

  <section class="summary-block">
    <h2>Where the snow looks best</h2>
    {conclusion}
  </section>

  {_alert_block(report, fetch)}

  <section class="forecast" id="forecast">
    <div class="section-head">
      <h2>Resort × date</h2>
      <p>Consensus is the default. A powder label needs cold snow and at least {FRESH_SNOW_MM:.0f} mm of mid-mountain precipitation in the 24 hours ending at 16:00. Cold dry snow means the mountain is cold, but there is little new snow. The small line is 24-hour precipitation and how many independent models agree. Best Match is left out of that count when it copies another model hour by hour.</p>
    </div>
    {_model_tabs(config)}
    <div id="matrix">{_summary_table(config, report)}</div>
    {_legend()}
  </section>

  <details class="fold">
    <summary>Supporting numbers by day</summary>
    <p class="lead">Temperature, wet-bulb, and precipitation are medians of the independent daytime model values. Freezing level uses the model value when it is available. ECMWF and JMA usually omit that field on Open-Meteo, so the tool estimates it from base, mid, and top temperatures. The 24-hour column is mid-mountain precipitation ending at 16:00. Open-Meteo snowfall is about precipitation × 0.7 cm/mm, so the snow-to-liquid ratio stays near 7:1. This report does not use that ratio to judge dry or wet snow.</p>
    {_support_tables(config, report)}
  </details>

  <details class="fold">
    <summary>Recent conditions · SURF&amp;SNOW, {SNAPSHOT_DATE}</summary>
    <p class="lead">These are snow depth, snow type, and open-status snapshots from public pages, for comparison before a trip. They are not inputs to the forecast and are not written as forecast conclusions. Check the original pages again before you travel. Labels are English translations of the Japanese page text.</p>
    {_observations(config)}
  </details>

  <section class="notes-block">
    <h2>Resort notes</h2>
    <p class="lead">Open a resort for each day’s temperatures, freezing level, new-snow amount, and model calls.</p>
    {_resort_details(config, report)}
  </section>

  <section class="method">
    <h2>Method, limits, and sources</h2>
    <ul>
      <li>Each call uses daytime skiing hours (about 08:00–16:00 Japan time): base, mid, and top temperature and wet-bulb temperature, the freezing level relative to those elevations, precipitation type, and agreement among independent models.</li>
      <li>Dry powder: mid-mountain wet-bulb clearly below about −5°C or air temperature about ≤ −6°C, freezing level below the base, no credible rain, and at least {FRESH_SNOW_MM:.0f} mm of mid-mountain precipitation in the 24 hours ending at 16:00. Medium powder uses the same new-snow check at milder temperatures. Cold dry snow and dry snow are the same temperature calls when that 24-hour amount is below {FRESH_SNOW_MM:.0f} mm. Dry above, wet below: freezing level between base and mid, or the base near or above 0°C while the mountain stays cold. Wet snow: wet-bulb near 0°C at skiing elevation. Rain or mixed: wet-bulb above 0°C with precipitation, or credible rain after filtering.</li>
      <li>Best Match is a blend. When its hourly temperature and precipitation match ECMWF, JMA, or GFS for that resort and day, it is still shown, but it is not counted as a separate vote and it is left out of the consensus median.</li>
      <li><strong>Snow-to-liquid limit:</strong> Open-Meteo documents snowfall as precipitation converted at about 7 cm of snow per 10 mm of water. Even at −19°C in Niseko, that ratio barely changes, so it cannot separate dry powder from wet snow. The {FRESH_SNOW_MM:.0f} mm rule only asks whether new precipitation fell.</li>
      <li>Open-Meteo's rain field sometimes shows small false values at cold high elevations. When wet-bulb is clearly below 0°C, the tool ignores those small amounts and uses wet-bulb, freezing level, and model agreement instead.</li>
      <li>JMA MSM forecasts reach about 4 days. Beyond that, JMA seamless is mainly the coarser GSM. Near term, Best Match in Japan prefers MSM, then falls back to the global models.</li>
      <li>Mountain grids can still smooth terrain. Coordinates and elevations can be edited in <code>resorts.json</code>. This report is a model forecast, not a field observation.</li>
      <li>On-site snow can be compared with <a href="https://surfsnow.jp/">SURF&amp;SNOW</a>. The condition cards come from a {SNAPSHOT_DATE} snapshot of public pages. Running the tool does not scrape that site.</li>
      <li>Weather data from <a href="https://open-meteo.com/">Open-Meteo.com</a>, licensed CC BY 4.0. The underlying models come from ECMWF, NOAA, JMA, and other agencies.</li>
    </ul>
  </section>
</main>
<script>
{_model_script(config, report)}
</script>
</body>
</html>
"""


def build_conclusion(config: ResortConfig, report: ForecastReport) -> str:
    if not report.data_ok:
        errors = "; ".join(report.fetch_errors) if report.fetch_errors else "No usable forecast."
        return (
            "<p>No usable live forecast was retrieved, so this report gives no snow-quality call and invents no numbers.</p>"
            f"<p class='warn'>{html.escape(errors)}</p>"
        )

    scores: list[tuple[int, int, int, Resort]] = []
    wet_resorts: list[str] = []
    cold_resorts: list[str] = []
    for resort in config.resorts:
        days = [report.resort_days[resort.id][day] for day in report.days]
        dry = sum(1 for item in days if item.quality == "dry_powder")
        medium = sum(1 for item in days if item.quality == "medium_powder")
        cold = sum(1 for item in days if item.quality in {"cold_dry", "dry_snow"})
        split = sum(1 for item in days if item.quality == "upper_dry_base_wet")
        wet = sum(1 for item in days if item.quality in {"wet_snow", "rain_mix"})
        scores.append((dry, medium, cold, resort))
        if cold:
            cold_resorts.append(resort.name_en)
        if wet or split:
            wet_resorts.append(resort.name_en)

    scores.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best = [item[3].name_en for item in scores if item[0] == scores[0][0] and item[0] > 0]
    if not best:
        best = [scores[0][3].name_en]

    if scores[0][0] > 0:
        lead = (
            f"<p>From {report.start.isoformat()} to {report.end.isoformat()}, "
            f"the steadiest fresh dry-powder signal is at <strong>{', '.join(best)}</strong>. "
            "A day counts only when the snow is cold and enough new precipitation fell.</p>"
        )
    else:
        lead = (
            f"<p>From {report.start.isoformat()} to {report.end.isoformat()}, "
            "no resort has a fresh dry-powder day in this forecast. "
            f"The least-wet signal is at <strong>{html.escape(best[0])}</strong>.</p>"
        )
    parts = [lead]
    if cold_resorts:
        parts.append(
            "<p>Cold or dry, with little new snow on at least one day: "
            + ", ".join(cold_resorts)
            + ".</p>"
        )
    if wet_resorts:
        parts.append(
            "<p>Watch the base or the precipitation type at "
            + ", ".join(wet_resorts)
            + ".</p>"
        )
    parts.append(
        "<p>This is a model forecast, not a resort measurement. Before travel, check the latest forecast and on-site snow reports such as SURF&amp;SNOW.</p>"
    )
    return "\n".join(parts)


def _alert_block(report: ForecastReport, fetch: FetchResult | None) -> str:
    messages = list(report.fetch_errors)
    if fetch and fetch.errors:
        messages.extend(fetch.errors)
    if not messages:
        return ""
    items = "".join(f"<li>{html.escape(msg)}</li>" for msg in messages)
    return f"<section class='warn'><h2>Data warnings</h2><ul>{items}</ul></section>"


def _day_heading(day: date) -> str:
    return (
        f"<span class='dow'>{day.strftime('%a')}</span>"
        f"<span class='dom'>{day.strftime('%d %b')}</span>"
    )


def _summary_table(config: ResortConfig, report: ForecastReport) -> str:
    head = "".join(f"<th scope='col'>{_day_heading(day)}</th>" for day in report.days)
    rows = []
    for resort in config.resorts:
        cells = []
        for day in report.days:
            item = report.resort_days[resort.id][day]
            cells.append(_quality_cell(item))
        rows.append(
            "<tr>"
            f"<th scope='row'><span class='name'>{html.escape(resort.name_en)}</span>"
            f"<span class='region'>{html.escape(resort.region)}</span></th>"
            + "".join(cells)
            + "</tr>"
        )
    return (
        "<div class='table-wrap'><table class='summary'>"
        "<caption>Consensus snow quality. Scroll sideways to see every date.</caption>"
        f"<thead><tr><th scope='col'>Resort</th>{head}</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _snow_text(value: float | None) -> str:
    if value is None:
        return "snow n/a"
    return f"{value:.1f} mm"


def _quality_cell(item: ResortDay) -> str:
    klass = QUALITY_CLASS[item.quality]
    label = QUALITY_SHORT[item.quality]
    bits = []
    if item.quality != "unknown":
        bits.append(_snow_text(item.fresh_snow_mm))
        bits.append(item.agreement)
    extra = f"<small>{html.escape(' · '.join(bits))}</small>" if bits else ""
    return (
        f"<td class='{klass}' title='{html.escape(QUALITY_LABEL[item.quality])}'>"
        f"<strong>{html.escape(label)}</strong>{extra}</td>"
    )


def _model_tabs(config: ResortConfig) -> str:
    buttons = [
        '<button type="button" class="tab active" role="tab" aria-selected="true" data-model="consensus">Consensus</button>'
    ]
    for model in config.models:
        label = MODEL_LABELS.get(model, model)
        buttons.append(
            f'<button type="button" class="tab" role="tab" aria-selected="false" data-model="{html.escape(model)}">{html.escape(label)}</button>'
        )
    return '<div class="tabs" id="modelTabs" role="tablist" aria-label="Forecast model">' + "".join(buttons) + "</div>"


def _observations(config: ResortConfig) -> str:
    cards = []
    for resort in config.resorts:
        item = OBSERVATIONS.get(resort.id)
        if not item:
            continue
        cards.append(
            "<article class='obs'>"
            f"<h3>{html.escape(resort.name_en)}</h3>"
            f"<p>Depth {html.escape(item['depth'])} · snow {html.escape(item['quality'])} · {html.escape(item['status'])}</p>"
            f"<p><a href='{html.escape(item['url'])}'>Source</a></p>"
            "</article>"
        )
    source = html.escape(SNAPSHOT_SOURCE)
    return (
        f"<p class='fine'>Snapshot date {html.escape(SNAPSHOT_DATE)}. Full list: <a href='{source}'>SURF&amp;SNOW open and snow-depth list</a>.</p>"
        "<div class='obs-grid'>" + "".join(cards) + "</div>"
    )


def _model_script(config: ResortConfig, report: ForecastReport) -> str:
    payload = {"consensus": _matrix_payload(config, report, None)}
    for model in config.models:
        payload[model] = _matrix_payload(config, report, model)
    data = json.dumps(payload, ensure_ascii=False)
    days = json.dumps(
        [{"dow": day.strftime("%a"), "dom": day.strftime("%d %b")} for day in report.days]
    )
    return f"""
const DATA = {data};
const DAYS = {days};
function cell(item) {{
  const extra = item.extra ? `<small>${{item.extra}}</small>` : "";
  return `<td class="${{item.klass}}" title="${{item.title}}"><strong>${{item.label}}</strong>${{extra}}</td>`;
}}
function render(model) {{
  const rows = DATA[model] || DATA.consensus;
  const head = DAYS.map(d => `<th scope="col"><span class="dow">${{d.dow}}</span><span class="dom">${{d.dom}}</span></th>`).join("");
  const body = rows.map(row => {{
    const cells = row.days.map(cell).join("");
    return `<tr><th scope="row"><span class="name">${{row.name}}</span><span class="region">${{row.region}}</span></th>${{cells}}</tr>`;
  }}).join("");
  document.getElementById("matrix").innerHTML =
    `<div class="table-wrap"><table class="summary"><caption>Scroll sideways to see every date.</caption><thead><tr><th scope="col">Resort</th>${{head}}</tr></thead><tbody>${{body}}</tbody></table></div>`;
  document.querySelectorAll("#modelTabs .tab").forEach(btn => {{
    const on = btn.dataset.model === model;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-selected", on ? "true" : "false");
  }});
}}
document.getElementById("modelTabs").addEventListener("click", (event) => {{
  const btn = event.target.closest("button[data-model]");
  if (btn) render(btn.dataset.model);
}});
document.getElementById("modelTabs").addEventListener("keydown", (event) => {{
  const tabs = [...document.querySelectorAll("#modelTabs .tab")];
  const index = tabs.indexOf(document.activeElement);
  if (index < 0) return;
  let next = index;
  if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
  else if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
  else return;
  event.preventDefault();
  tabs[next].focus();
  render(tabs[next].dataset.model);
}});
"""


def _matrix_payload(config: ResortConfig, report: ForecastReport, model: str | None) -> list[dict]:
    rows = []
    for resort in config.resorts:
        days = []
        for day in report.days:
            item = report.resort_days[resort.id][day]
            if model is None:
                quality = item.quality
                bits = []
                if quality != "unknown":
                    bits.append(_snow_text(item.fresh_snow_mm))
                    bits.append(item.agreement)
                extra = " · ".join(bits)
            else:
                match = next((md for md in item.model_days if md.model == model), None)
                quality = match.quality if match else "unknown"
                extra = "" if match is None else _snow_text(match.fresh_snow_mm)
                if match and match.duplicate_of:
                    extra += " · copy"
            days.append(
                {
                    "label": QUALITY_SHORT[quality],
                    "title": QUALITY_LABEL[quality],
                    "klass": QUALITY_CLASS[quality],
                    "extra": extra,
                }
            )
        rows.append({"name": resort.name_en, "region": resort.region, "days": days})
    return rows


def _legend() -> str:
    chips = []
    for key in LEGEND_KEYS:
        chips.append(
            f"<span class='chip {QUALITY_CLASS[key]}'>{QUALITY_LABEL[key]}</span>"
        )
    return "<p class='legend'>" + "".join(chips) + "</p>"


def _support_tables(config: ResortConfig, report: ForecastReport) -> str:
    blocks = []
    for day in report.days:
        rows = []
        for resort in config.resorts:
            item = report.resort_days[resort.id][day]
            mid = item.bands["mid"]
            base = item.bands["base"]
            top = item.bands["top"]
            rows.append(
                "<tr>"
                f"<th>{html.escape(resort.name_en)}</th>"
                f"<td class='{QUALITY_CLASS[item.quality]}'>{QUALITY_LABEL[item.quality]}</td>"
                f"<td>{_num(item.fresh_snow_mm)}</td>"
                f"<td>{_num(item.consensus_freezing_level_m, 0)}</td>"
                f"<td>{_num(base.t_mean)}</td>"
                f"<td>{_num(mid.t_mean)}</td>"
                f"<td>{_num(top.t_mean)}</td>"
                f"<td>{_num(mid.tw_mean)}</td>"
                f"<td>{_num(mid.precip_mm)}</td>"
                f"<td>{_num(mid.rain_mm)}</td>"
                f"<td>{html.escape(item.agreement)}</td>"
                "</tr>"
            )
        blocks.append(
            f"<h3>{day.isoformat()} · {day.strftime('%A')}</h3>"
            "<div class='table-wrap'><table class='support'>"
            "<thead><tr>"
            "<th>Resort</th><th>Call</th><th>24 h snow mm</th><th>Freezing level m</th>"
            "<th>Base temp</th><th>Mid temp</th><th>Top temp</th>"
            "<th>Mid wet-bulb</th><th>Mid precip mm</th><th>Mid rain mm</th><th>Agree</th>"
            "</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>"
        )
    return "".join(blocks)


def _resort_details(config: ResortConfig, report: ForecastReport) -> str:
    sections = []
    for resort in config.resorts:
        day_blocks = []
        for day in report.days:
            item = report.resort_days[resort.id][day]
            reasons = "".join(f"<li>{html.escape(reason)}</li>" for reason in item.reasons)
            snow = _snow_text(item.fresh_snow_mm)
            day_blocks.append(
                f"<article class='day'>"
                f"<h4>{day.isoformat()} · <span class='{QUALITY_CLASS[item.quality]} pad'>"
                f"{QUALITY_LABEL[item.quality]}</span> · {html.escape(snow)} in 24 h"
                f" · independent models {html.escape(item.agreement)}</h4>"
                f"{_band_table(item)}"
                f"{_model_table(item)}"
                f"<ul class='reasons'>{reasons}</ul>"
                f"<p class='hint'>{html.escape(QUALITY_HINT[item.quality])}</p>"
                "</article>"
            )
        sections.append(
            "<details class='resort'>"
            f"<summary><strong>{html.escape(resort.name_en)}</strong> "
            f"{html.escape(resort.region)} · "
            f"{resort.lat:.3f}, {resort.lon:.3f} · "
            f"{resort.base_m:.0f}/{resort.mid_m:.0f}/{resort.top_m:.0f} m</summary>"
            f"{''.join(day_blocks)}"
            "</details>"
        )
    return "".join(sections)


def _band_table(item: ResortDay) -> str:
    rows = []
    for band in ELEVATIONS:
        stats = item.bands[band]
        rows.append(
            "<tr>"
            f"<th>{ELEVATION_LABELS[band]} {stats.elevation_m:.0f} m</th>"
            f"<td>{QUALITY_LABEL[stats.quality]}</td>"
            f"<td>{_num(stats.t_mean)}</td>"
            f"<td>{_num(stats.t_max)}</td>"
            f"<td>{_num(stats.tw_mean)}</td>"
            f"<td>{_num(stats.tw_max)}</td>"
            f"<td>{_num(stats.precip_mm)}</td>"
            f"<td>{_num(stats.rain_mm_raw)}</td>"
            f"<td>{_num(stats.rain_mm)}</td>"
            f"<td>{_num(stats.snowfall_cm)}</td>"
            "</tr>"
        )
    return (
        "<div class='table-wrap'><table class='bands'>"
        "<thead><tr><th>Elevation</th><th>Band call</th><th>Mean temp</th><th>Max temp</th>"
        "<th>Mean wet-bulb</th><th>Max wet-bulb</th><th>Precip mm</th><th>Raw rain mm</th>"
        "<th>Filtered rain mm</th><th>Snowfall cm*</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        "<p class='fine'>* Snowfall centimetres are reference only. The Open-Meteo snow-to-liquid ratio stays near 7:1.</p>"
    )


def _model_table(item: ResortDay) -> str:
    if not item.model_days:
        return "<p>No per-model data.</p>"
    rows = []
    for model_day in item.model_days:
        mid = model_day.bands["mid"]
        source = "model" if model_day.freezing_level_source == "model" else "estimated"
        vote = "counted"
        if model_day.duplicate_of:
            vote = "copy, not counted"
        rows.append(
            "<tr>"
            f"<th>{html.escape(MODEL_LABELS.get(model_day.model, model_day.model))}</th>"
            f"<td>{QUALITY_LABEL[model_day.quality]}</td>"
            f"<td>{vote}</td>"
            f"<td>{_num(model_day.fresh_snow_mm)}</td>"
            f"<td>{_num(model_day.freezing_level_m, 0)} ({source})</td>"
            f"<td>{_num(mid.t_mean)}</td>"
            f"<td>{_num(mid.tw_mean)}</td>"
            f"<td>{_num(mid.precip_mm)}</td>"
            f"<td>{_num(mid.rain_mm)}</td>"
            "</tr>"
        )
    return (
        "<div class='table-wrap'><table class='models'>"
        "<thead><tr><th>Model</th><th>Call</th><th>Vote</th><th>24 h snow mm</th><th>Freezing level</th>"
        "<th>Mid temp</th><th>Mid wet-bulb</th><th>Mid precip</th><th>Mid filtered rain</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _num(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def _css() -> str:
    return """
:root {
  color-scheme: light;
  --ink: #1c2830;
  --muted: #3e5160;
  --line: #d5dee4;
  --paper: #f3f6f8;
  --card: #ffffff;
  --navy: #16344c;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  background: var(--paper);
  color: var(--ink);
  line-height: 1.5;
}
.skip {
  position: absolute; left: -999px; top: 8px;
  background: #fff; color: var(--navy); padding: 8px 12px;
}
.skip:focus { left: 8px; z-index: 5; }
main { max-width: 1280px; margin: 0 auto; padding: 0 16px 56px; }
.hero {
  margin: 0 -16px 18px;
  padding: 28px 16px 22px;
  background: var(--navy);
  color: #f4f8fb;
}
.eyebrow {
  margin: 0;
  letter-spacing: .12em;
  text-transform: uppercase;
  font-size: 12px;
  color: #c5d5e2;
}
h1 { margin: 6px 0 8px; font-size: 30px; line-height: 1.15; font-weight: 650; }
h2 { margin: 0 0 8px; font-size: 20px; }
h3 { margin: 18px 0 8px; font-size: 16px; }
h4 { margin: 0 0 8px; font-size: 15px; }
.window, .meta { margin: 0; color: #d5e2ec; }
.meta { margin-top: 4px; font-size: 14px; }
.lead, .fine, .hint, .section-head p { color: var(--muted); }
.summary-block, .forecast, .notes-block, .method, .fold, .warn {
  background: var(--card);
  border: 1px solid var(--line);
  padding: 16px 16px 12px;
  margin: 14px 0;
}
.summary-block { border-top: 3px solid var(--navy); }
.summary-block p { margin: 0 0 8px; }
.warn { background: #fff7ed; border-color: #fdba74; }
.section-head p { margin: 0 0 10px; }
.table-wrap { overflow-x: auto; margin: 8px 0 12px; }
table { border-collapse: separate; border-spacing: 0; width: 100%; font-size: 13px; }
caption { text-align: left; color: var(--muted); font-size: 12px; margin: 0 0 6px; }
th, td { border-bottom: 1px solid var(--line); padding: 7px 6px; text-align: center; }
thead th { background: #e7eef3; font-weight: 650; color: var(--navy); }
.dow, .dom, .name, .region { display: block; }
.dow { font-size: 11px; letter-spacing: .04em; text-transform: uppercase; }
.dom { font-size: 13px; }
tbody th { text-align: left; }
.summary th:first-child, .summary td:first-child {
  position: sticky; left: 0; z-index: 1;
  background: #fff;
  min-width: 132px;
  box-shadow: 6px 0 8px -6px rgba(22, 52, 76, .35);
}
.summary td { overflow: hidden; }
.summary thead th:first-child { z-index: 2; background: #e7eef3; }
.summary td { min-width: 108px; vertical-align: top; }
.summary td strong { display: block; font-size: 12px; line-height: 1.25; }
.name { font-weight: 700; }
.region { color: var(--muted); font-size: 11px; font-weight: 400; }
small { display: block; margin-top: 2px; font-size: 11px; color: inherit; opacity: .9; }
.q-dry { background: #d5e8f6; color: #0d3a5c; }
.q-med { background: #d7f0ea; color: #0e4a42; }
.q-cold { background: #e7edf1; color: #243642; box-shadow: inset 0 0 0 1px #8aa0ae; }
.q-settled { background: #eef2e8; color: #314226; }
.q-split { background: #f8e7c4; color: #6d4308; }
.q-wet { background: #f6dccb; color: #7a3410; }
.q-rain { background: #f6d4d4; color: #7d1d1d; }
.q-unk { background: #eef1f3; color: #3e5160; }
.legend { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 4px; }
.tabs { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 10px; }
.tab {
  border: 1px solid #b7c6d0; background: #fff; color: var(--navy);
  border-radius: 4px; padding: 6px 10px; cursor: pointer; font: inherit;
}
.tab.active { background: var(--navy); color: #fff; border-color: var(--navy); }
.tab:focus-visible, .resort summary:focus-visible, .fold summary:focus-visible, a:focus-visible {
  outline: 2px solid #0b6bcb; outline-offset: 2px;
}
.obs-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 8px; margin-bottom: 8px; }
.obs { border-top: 1px solid var(--line); padding: 8px 0; }
.obs h3 { margin: 0 0 4px; font-size: 15px; }
.obs p { margin: 0 0 3px; font-size: 13px; color: var(--muted); }
.chip, .pad { display: inline-block; padding: 2px 8px; font-size: 12px; }
.fold summary, .resort summary { cursor: pointer; font-weight: 650; }
.fold { padding-bottom: 8px; }
.resort { border-top: 1px solid var(--line); padding: 10px 0; }
.day { background: #f7fafb; padding: 12px; margin: 10px 0 12px; }
.reasons { margin: 8px 0; padding-left: 18px; }
.method ul { padding-left: 18px; }
.method li { margin: 0 0 8px; }
a { color: #0b4f8a; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
@media (max-width: 720px) {
  h1 { font-size: 24px; }
  .summary-block, .forecast, .notes-block, .method, .fold, .warn { padding: 12px 10px 8px; }
  .summary th:first-child { min-width: 112px; }
}
"""
