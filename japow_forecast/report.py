"""Render a self-contained English HTML report."""

from __future__ import annotations

import html
import json
from datetime import date, datetime
from pathlib import Path

from japow_forecast.classify import (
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
    "upper_dry_base_wet": "q-split",
    "wet_snow": "q-wet",
    "rain_mix": "q-rain",
    "unknown": "q-unk",
}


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
<meta name="description" content="Snow-quality forecast for Japanese ski resorts: dry powder, medium powder, dry above and wet below, wet snow, and rain or mixed. Data from Open-Meteo multi-model forecasts.">
<meta property="og:title" content="Japan snow-quality forecast {report.start.isoformat()} – {report.end.isoformat()}">
<meta property="og:description" content="Multi-model snow-quality forecast for {len(config.resorts)} Japanese ski resorts, with freezing level, temperature, wet-bulb, and precipitation.">
<meta property="og:type" content="website">
<meta name="twitter:card" content="summary">
<style>
{_css()}
</style>
</head>
<body>
<main>
  <header class="hero">
    <p class="eyebrow">japow-forecast · open-source snow-quality forecast</p>
    <h1>Japan ski-resort snow-quality report</h1>
    <p class="window">Forecast window: {report.start.isoformat()} to {report.end.isoformat()} (Japan dates) · daytime 08:00–16:00 JST</p>
    <p class="meta">Source: <a href="https://open-meteo.com/">Open-Meteo</a>
      (Best Match / ECMWF IFS / GFS / JMA) · fetched {html.escape(fetched_label)}</p>
  </header>

  <section class="card conclusion">
    <h2>Summary</h2>
    {conclusion}
  </section>

  {_alert_block(report, fetch)}

  <section class="card">
    <h2>Resort × date</h2>
    <p class="lead">The default view is the multi-model consensus. Use the buttons to switch to Best Match, ECMWF, GFS, or JMA. The small number is how many models agree. Open a resort below for temperature, wet-bulb, freezing level, and precipitation.</p>
    {_model_tabs(config)}
    <div id="matrix">{_summary_table(config, report)}</div>
    {_legend()}
  </section>

  <section class="card">
    <h2>Supporting data</h2>
    <p class="lead">Temperature, wet-bulb, and precipitation are medians of the daytime model values. Freezing level uses the model value when it is available. ECMWF and JMA usually omit that field on Open-Meteo, so the tool estimates it from base, mid, and top temperatures. Open-Meteo snowfall is about precipitation × 0.7 cm/mm, so the snow-to-liquid ratio stays near 7:1. This report does not use that ratio to judge dry or wet snow.</p>
    {_support_tables(config, report)}
  </section>

  <section class="card">
    <h2>Recent conditions (SURF&amp;SNOW, {SNAPSHOT_DATE})</h2>
    <p class="lead">These are snow depth, snow type, and open-status snapshots from public pages, for comparison before a trip. They are not inputs to the forecast and are not written as forecast conclusions. Check the original pages again before you travel. Labels are English translations of the Japanese page text.</p>
    {_observations(config)}
  </section>

  <section class="card">
    <h2>Resort notes</h2>
    {_resort_details(config, report)}
  </section>

  <section class="card notes">
    <h2>Method, limits, and sources</h2>
    <ul>
      <li>Each call uses daytime skiing hours (about 08:00–16:00 Japan time): base, mid, and top temperature and wet-bulb temperature, the freezing level relative to those elevations, precipitation type, and agreement among ECMWF, GFS, JMA, and Best Match.</li>
      <li>Dry powder: mid-mountain wet-bulb clearly below about −5°C or air temperature about ≤ −6°C, freezing level below the base, and no credible rain. Medium powder: still below freezing, but milder. Dry above, wet below: freezing level between base and mid, or the base near or above 0°C while the mountain stays cold. Wet snow: wet-bulb near 0°C at skiing elevation. Rain or mixed: wet-bulb above 0°C with precipitation, or credible rain after filtering.</li>
      <li><strong>Snow-to-liquid limit:</strong> Open-Meteo documents snowfall as precipitation converted at about 7 cm of snow per 10 mm of water. Even at −19°C in Niseko, that ratio barely changes, so it cannot separate dry powder from wet snow.</li>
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

    scores: list[tuple[int, int, Resort]] = []
    wet_notes: list[str] = []
    dry_notes: list[str] = []
    for resort in config.resorts:
        days = [report.resort_days[resort.id][day] for day in report.days]
        dry = sum(1 for item in days if item.quality == "dry_powder")
        medium = sum(1 for item in days if item.quality == "medium_powder")
        split = sum(1 for item in days if item.quality == "upper_dry_base_wet")
        wet = sum(1 for item in days if item.quality in {"wet_snow", "rain_mix"})
        scores.append((dry, medium, resort))
        if dry >= 3:
            dry_notes.append(f"{resort.name_en} ({dry} dry-powder days)")
        if wet or split:
            bits = []
            if split:
                bits.append(f"{split} dry-above, wet-below days")
            if wet:
                bits.append(f"{wet} wet-snow or mixed days")
            wet_notes.append(f"{resort.name_en} ({', '.join(bits)})")

    scores.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best = [item[2].name_en for item in scores if item[0] == scores[0][0] and item[0] > 0]
    if not best:
        best = [scores[0][2].name_en]

    parts = [
        f"<p>From {report.start.isoformat()} to {report.end.isoformat()}, "
        f"the current multi-model forecast shows the steadiest dry-powder signal at <strong>{', '.join(best)}</strong>. "
        "Hokkaido and other cold, higher-latitude resorts usually hold dry snow more easily than low bases on Honshu.</p>"
    ]
    if dry_notes:
        parts.append("<p>More dry-powder days: " + ", ".join(dry_notes) + ".</p>")
    if wet_notes:
        parts.append(
            "<p>Watch for base warming or a change in precipitation type: " + ", ".join(wet_notes) + ".</p>"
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
    return f"<section class='card warn'><h2>Data warnings</h2><ul>{items}</ul></section>"


def _summary_table(config: ResortConfig, report: ForecastReport) -> str:
    head = "".join(f"<th>{day.strftime('%m-%d')}</th>" for day in report.days)
    rows = []
    for resort in config.resorts:
        cells = []
        for day in report.days:
            item = report.resort_days[resort.id][day]
            cells.append(_quality_cell(item))
        rows.append(
            "<tr>"
            f"<th><span class='zh'>{html.escape(resort.name_en)}</span>"
            f"<span class='en'>{html.escape(resort.region)}</span></th>"
            + "".join(cells)
            + "</tr>"
        )
    return (
        "<div class='table-wrap'><table class='summary'>"
        f"<thead><tr><th>Resort</th>{head}</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _quality_cell(item: ResortDay) -> str:
    klass = QUALITY_CLASS[item.quality]
    label = QUALITY_LABEL[item.quality]
    extra = "" if item.quality == "unknown" else f"<small>{html.escape(item.agreement)}</small>"
    return f"<td class='{klass}'><strong>{html.escape(label)}</strong>{extra}</td>"


def _model_tabs(config: ResortConfig) -> str:
    buttons = ['<button type="button" class="tab active" data-model="consensus">Consensus</button>']
    for model in config.models:
        label = MODEL_LABELS.get(model, model)
        buttons.append(
            f'<button type="button" class="tab" data-model="{html.escape(model)}">{html.escape(label)}</button>'
        )
    return '<div class="tabs" id="modelTabs">' + "".join(buttons) + "</div>"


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
    days = json.dumps([day.strftime("%m-%d") for day in report.days])
    return f"""
const DATA = {data};
const DAYS = {days};
function cell(item) {{
  const extra = item.extra ? `<small>${{item.extra}}</small>` : "";
  return `<td class="${{item.klass}}"><strong>${{item.label}}</strong>${{extra}}</td>`;
}}
function render(model) {{
  const rows = DATA[model] || DATA.consensus;
  const head = DAYS.map(d => `<th>${{d}}</th>`).join("");
  const body = rows.map(row => {{
    const cells = row.days.map(cell).join("");
    return `<tr><th><span class="zh">${{row.name}}</span><span class="en">${{row.region}}</span></th>${{cells}}</tr>`;
  }}).join("");
  document.getElementById("matrix").innerHTML =
    `<div class="table-wrap"><table class="summary"><thead><tr><th>Resort</th>${{head}}</tr></thead><tbody>${{body}}</tbody></table></div>`;
  document.querySelectorAll("#modelTabs .tab").forEach(btn => {{
    btn.classList.toggle("active", btn.dataset.model === model);
  }});
}}
document.getElementById("modelTabs").addEventListener("click", (event) => {{
  const btn = event.target.closest("button[data-model]");
  if (btn) render(btn.dataset.model);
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
                extra = "" if quality == "unknown" else item.agreement
            else:
                match = next((md for md in item.model_days if md.model == model), None)
                quality = match.quality if match else "unknown"
                extra = ""
            days.append(
                {
                    "label": QUALITY_LABEL[quality],
                    "klass": QUALITY_CLASS[quality],
                    "extra": extra,
                }
            )
        rows.append({"name": resort.name_en, "region": resort.region, "days": days})
    return rows


def _legend() -> str:
    chips = []
    for key in ("dry_powder", "medium_powder", "upper_dry_base_wet", "wet_snow", "rain_mix"):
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
                f"<td>{_num(item.consensus_freezing_level_m, 0)}</td>"
                f"<td>{_num(base.t_mean)}</td>"
                f"<td>{_num(mid.t_mean)}</td>"
                f"<td>{_num(top.t_mean)}</td>"
                f"<td>{_num(base.tw_mean)}</td>"
                f"<td>{_num(mid.tw_mean)}</td>"
                f"<td>{_num(top.tw_mean)}</td>"
                f"<td>{_num(mid.precip_mm)}</td>"
                f"<td>{_num(base.rain_mm)}</td>"
                f"<td>{_num(mid.rain_mm)}</td>"
                f"<td>{html.escape(item.agreement)}</td>"
                "</tr>"
            )
        blocks.append(
            f"<h3>{day.isoformat()}</h3>"
            "<div class='table-wrap'><table class='support'>"
            "<thead><tr>"
            "<th>Resort</th><th>Call</th><th>Freezing level m</th>"
            "<th>Base temp</th><th>Mid temp</th><th>Top temp</th>"
            "<th>Base wet-bulb</th><th>Mid wet-bulb</th><th>Top wet-bulb</th>"
            "<th>Mid precip mm</th><th>Base rain mm</th><th>Mid rain mm</th><th>Agree</th>"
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
            day_blocks.append(
                f"<article class='day'>"
                f"<h4>{day.isoformat()} · <span class='{QUALITY_CLASS[item.quality]} pad'>"
                f"{QUALITY_LABEL[item.quality]}</span> · model agreement {html.escape(item.agreement)}</h4>"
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
        rows.append(
            "<tr>"
            f"<th>{html.escape(MODEL_LABELS.get(model_day.model, model_day.model))}</th>"
            f"<td>{QUALITY_LABEL[model_day.quality]}</td>"
            f"<td>{_num(model_day.freezing_level_m, 0)} ({source})</td>"
            f"<td>{_num(mid.t_mean)}</td>"
            f"<td>{_num(mid.tw_mean)}</td>"
            f"<td>{_num(mid.precip_mm)}</td>"
            f"<td>{_num(mid.rain_mm)}</td>"
            "</tr>"
        )
    return (
        "<div class='table-wrap'><table class='models'>"
        "<thead><tr><th>Model</th><th>Call</th><th>Freezing level</th>"
        "<th>Mid temp</th><th>Mid wet-bulb</th><th>Mid precip</th><th>Mid filtered rain</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _num(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def _css() -> str:
    return """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body {
  margin: 0; font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  background: #f4f1ea; color: #1f2933;
  line-height: 1.55;
}
main { max-width: 1360px; margin: 0 auto; padding: 28px 18px 64px; }
.hero { margin-bottom: 18px; }
.eyebrow { letter-spacing: .08em; text-transform: uppercase; color: #6b7280; font-size: 12px; }
h1 { margin: 4px 0 8px; font-size: 32px; }
h2 { margin: 0 0 10px; font-size: 22px; }
h3 { margin: 22px 0 8px; font-size: 18px; }
h4 { margin: 0 0 8px; font-size: 16px; }
.window, .meta, .lead, .fine, .hint { color: #4b5563; }
.card {
  background: #fff; border: 1px solid #e5e0d6; border-radius: 16px;
  padding: 18px 18px 8px; margin: 16px 0; box-shadow: 0 8px 24px rgba(31,41,51,.04);
}
.conclusion { border-color: #c9d7ea; background: #f7fbff; }
.warn { background: #fff7ed; border-color: #fdba74; }
.table-wrap { overflow-x: auto; margin: 8px 0 16px; }
table { border-collapse: collapse; width: 100%; font-size: 13px; }
th, td { border-bottom: 1px solid #eee7db; padding: 8px 7px; text-align: center; }
thead th { background: #f8f5ef; font-weight: 600; }
tbody th { text-align: left; white-space: nowrap; }
.summary td { min-width: 96px; }
.summary td strong { font-size: 12px; line-height: 1.25; }
.zh { display: block; font-weight: 700; }
.en { display: block; color: #6b7280; font-size: 11px; font-weight: 400; }
small { display: block; color: #4b5563; font-size: 11px; }
.q-dry { background: #dbeafe; color: #1e3a8a; }
.q-med { background: #e0f2fe; color: #075985; }
.q-split { background: #fef3c7; color: #92400e; }
.q-wet { background: #ffedd5; color: #9a3412; }
.q-rain { background: #fee2e2; color: #991b1b; }
.q-unk { background: #f3f4f6; color: #4b5563; }
.legend { display: flex; flex-wrap: wrap; gap: 8px; }
.tabs { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0 12px; }
.tab {
  border: 1px solid #d6d3cd; background: #f8f5ef; color: #374151;
  border-radius: 999px; padding: 6px 12px; cursor: pointer; font: inherit;
}
.tab.active { background: #1d4ed8; color: #fff; border-color: #1d4ed8; }
.obs-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-bottom: 12px; }
.obs { border: 1px solid #eee7db; border-radius: 12px; padding: 10px 12px; background: #fcfbf8; }
.obs h3 { margin: 0 0 6px; font-size: 15px; }
.obs p { margin: 0 0 4px; font-size: 13px; color: #4b5563; }
.chip, .pad { border-radius: 999px; padding: 3px 10px; font-size: 12px; }
.resort { border-top: 1px solid #eee7db; padding: 10px 0; }
.resort summary { cursor: pointer; }
.day { background: #fcfbf8; border-radius: 12px; padding: 12px; margin: 10px 0 14px; }
.reasons { margin: 8px 0; padding-left: 18px; }
.notes ul { padding-left: 18px; }
a { color: #1d4ed8; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
@media (max-width: 720px) {
  h1 { font-size: 26px; }
  .card { padding: 14px 12px 6px; }
}
"""
