"""Render a self-contained Simplified Chinese HTML report."""

from __future__ import annotations

import html
import json
from datetime import date, datetime
from pathlib import Path

from japow_forecast.classify import (
    QUALITY_HINT,
    QUALITY_ZH,
    ForecastReport,
    ResortDay,
)
from japow_forecast.fetch import FetchResult, shanghai_timestamp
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
    fetched_label = shanghai_timestamp(fetched) if fetched else "未能获取"
    conclusion = build_conclusion(config, report)
    return f"""<!DOCTYPE html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>日本雪场雪质预测 {report.start.isoformat()} – {report.end.isoformat()}</title>
<meta name="description" content="日本滑雪场雪质预测：干粉、中等粉雪、上干下湿、湿雪与雨雪。数据来自 Open-Meteo 多模式预报。">
<meta property="og:title" content="日本雪场雪质预测 {report.start.isoformat()} – {report.end.isoformat()}">
<meta property="og:description" content="10 个日本雪场的多模式雪质预报，含冻结高度、气温、湿球与降水依据。">
<meta property="og:type" content="website">
<meta property="og:image" content="og.png">
<meta name="twitter:card" content="summary_large_image">
<style>
{_css()}
</style>
</head>
<body>
<main>
  <header class="hero">
    <p class="eyebrow">japow-forecast · 开源雪质预测</p>
    <h1>日本雪场雪质预测报告</h1>
    <p class="window">预报窗口：{report.start.isoformat()} 至 {report.end.isoformat()}（日本日期） · 日间 08:00–16:00 JST</p>
    <p class="meta">数据源：<a href="https://open-meteo.com/">Open-Meteo</a>
      （Best Match / ECMWF IFS / GFS / JMA） · 抓取时间：{html.escape(fetched_label)}</p>
  </header>

  <section class="card conclusion">
    <h2>结论</h2>
    {conclusion}
  </section>

  {_alert_block(report, fetch)}

  <section class="card">
    <h2>雪场 × 日期</h2>
    <p class="lead">默认显示多模式综合判断。可用下方按钮切换 Best Match、ECMWF、GFS、JMA，交叉核对。数字为模式一致数。点开下方各雪场可看气温、湿球、冻结高度和降水。</p>
    {_model_tabs(config)}
    <div id="matrix">{_summary_table(config, report)}</div>
    {_legend()}
  </section>

  <section class="card">
    <h2>支持数据</h2>
    <p class="lead">气温、湿球、降水为各模式日间统计的中位数。冻结高度优先采用模式值；ECMWF 与 JMA 在 Open-Meteo 中通常不提供该字段，此时用山脚/山腰/山顶气温估算。Open-Meteo 降雪量接近降水量 × 0.7，雪水比几乎总是约 7:1，本报告不用它判断干湿。</p>
    {_support_tables(config, report)}
  </section>

  <section class="card">
    <h2>近况对照（SURF&amp;SNOW，{SNAPSHOT_DATE}）</h2>
    <p class="lead">下面是公开页面上的积雪、雪质和开放状态快照，用来对照出行前的现场条件。它们不参与本工具的雪质算法，也不会被写成预报结论。出发前请再打开原页面核对。</p>
    {_observations(config)}
  </section>

  <section class="card">
    <h2>分雪场说明</h2>
    {_resort_details(config, report)}
  </section>

  <section class="card notes">
    <h2>方法、局限与来源</h2>
    <ul>
      <li>判断依据是日间（约 08:00–16:00 日本时间）山脚、山腰、山顶的气温和湿球温度，冻结高度相对各海拔的位置，降水类型，以及 ECMWF、GFS、JMA、Best Match 的一致性。</li>
      <li>干粉：山腰湿球明显低于约 −5°C 或气温约 ≤ −6°C，冻结高度低于山脚，且无可信降雨。中等粉雪：仍低于冰点但更温和。上干下湿：冻结高度介于山脚与山腰，或山脚接近/高于 0°C 而山上仍冷。湿雪：滑雪高度湿球接近 0°C。雨雪：该高度湿球高于 0°C 且有降水，或过滤后仍有可信降雨。</li>
      <li><strong>雪水比局限：</strong>Open-Meteo 文档写明降雪由降水按约 7 cm 雪 / 10 mm 水换算。即便二世古气温 −10°C，该比值也几乎不变，因此不能用来区分干粉和湿雪。</li>
      <li>Open-Meteo 的 rain 字段在寒冷高海拔偶发小的虚假数值。本工具在湿球明显低于 0°C 时忽略这些小雨量，改看湿球、冻结高度和多模式一致性。</li>
      <li>JMA MSM 预报时效大约 4 天。更远的日期上，JMA seamless 主要是较粗的 GSM；Best Match 在日本近时效会优先 MSM，超出后回退到全球模式。</li>
      <li>山区网格仍可能平滑地形。坐标、海拔可在 <code>resorts.json</code> 中修改。本报告是模式预报，不是现场观测。</li>
      <li>现场雪质可对照 <a href="https://surfsnow.jp/">SURF&amp;SNOW</a>。报告中的近况卡片来自 {SNAPSHOT_DATE} 公开页面快照，运行工具时不会自动抓取该站。</li>
      <li>天气数据来自 <a href="https://open-meteo.com/">Open-Meteo.com</a>，许可 CC BY 4.0。原始模式来自 ECMWF、NOAA、JMA 等机构。</li>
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
        errors = "；".join(report.fetch_errors) if report.fetch_errors else "没有可用预报。"
        return (
            "<p>未能取得可用的实时预报，因此本报告不给出雪质判断，也不编造数字。</p>"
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
            dry_notes.append(f"{resort.name_zh}（{dry} 天干粉）")
        if wet or split:
            bits = []
            if split:
                bits.append(f"{split} 天上干下湿")
            if wet:
                bits.append(f"{wet} 天湿雪或雨雪")
            wet_notes.append(f"{resort.name_zh}（{'，'.join(bits)}）")

    scores.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best = [item[2].name_zh for item in scores if item[0] == scores[0][0] and item[0] > 0]
    if not best:
        best = [scores[0][2].name_zh]

    parts = [
        f"<p>在 {report.start.isoformat()} 至 {report.end.isoformat()} 这几天，"
        f"按当前多模式预报，干粉信号相对更稳的是<strong>{'、'.join(best)}</strong>。"
        "北海道与高纬寒冷雪场通常比本州低海拔山脚更容易保持干雪。</p>"
    ]
    if dry_notes:
        parts.append("<p>干粉日较多：" + "、".join(dry_notes) + "。</p>")
    if wet_notes:
        parts.append(
            "<p>需要留意山脚回暖或降水相态变化：" + "、".join(wet_notes) + "。</p>"
        )
    parts.append(
        "<p>这是模式预报，不是雪场实测。出行前请再对照临近预报和 SURF&amp;SNOW 等现场雪质信息。</p>"
    )
    return "\n".join(parts)


def _alert_block(report: ForecastReport, fetch: FetchResult | None) -> str:
    messages = list(report.fetch_errors)
    if fetch and fetch.errors:
        messages.extend(fetch.errors)
    if not messages:
        return ""
    items = "".join(f"<li>{html.escape(msg)}</li>" for msg in messages)
    return f"<section class='card warn'><h2>数据获取警告</h2><ul>{items}</ul></section>"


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
            f"<th><span class='zh'>{html.escape(resort.name_zh)}</span>"
            f"<span class='en'>{html.escape(resort.name_en)}</span></th>"
            + "".join(cells)
            + "</tr>"
        )
    return (
        "<div class='table-wrap'><table class='summary'>"
        f"<thead><tr><th>雪场</th>{head}</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _quality_cell(item: ResortDay) -> str:
    klass = QUALITY_CLASS[item.quality]
    label = QUALITY_ZH[item.quality]
    extra = "" if item.quality == "unknown" else f"<small>{html.escape(item.agreement)}</small>"
    return f"<td class='{klass}'><strong>{html.escape(label)}</strong>{extra}</td>"


def _model_tabs(config: ResortConfig) -> str:
    buttons = ['<button type="button" class="tab active" data-model="consensus">综合</button>']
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
            f"<h3>{html.escape(resort.name_zh)}</h3>"
            f"<p>积雪 {html.escape(item['depth'])} · 雪质 {html.escape(item['quality'])} · {html.escape(item['status'])}</p>"
            f"<p><a href='{html.escape(item['url'])}'>查看来源</a></p>"
            "</article>"
        )
    source = html.escape(SNAPSHOT_SOURCE)
    return (
        f"<p class='fine'>快照日期 {html.escape(SNAPSHOT_DATE)}，总表见 <a href='{source}'>SURF&amp;SNOW 开放与积雪列表</a>。</p>"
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
    return `<tr><th><span class="zh">${{row.zh}}</span><span class="en">${{row.en}}</span></th>${{cells}}</tr>`;
  }}).join("");
  document.getElementById("matrix").innerHTML =
    `<div class="table-wrap"><table class="summary"><thead><tr><th>雪场</th>${{head}}</tr></thead><tbody>${{body}}</tbody></table></div>`;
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
                    "label": QUALITY_ZH[quality],
                    "klass": QUALITY_CLASS[quality],
                    "extra": extra,
                }
            )
        rows.append({"zh": resort.name_zh, "en": resort.name_en, "days": days})
    return rows


def _legend() -> str:
    chips = []
    for key in ("dry_powder", "medium_powder", "upper_dry_base_wet", "wet_snow", "rain_mix"):
        chips.append(
            f"<span class='chip {QUALITY_CLASS[key]}'>{QUALITY_ZH[key]}</span>"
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
                f"<th>{html.escape(resort.name_zh)}</th>"
                f"<td class='{QUALITY_CLASS[item.quality]}'>{QUALITY_ZH[item.quality]}</td>"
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
            "<th>雪场</th><th>判断</th><th>冻结高度 m</th>"
            "<th>山脚气温</th><th>山腰气温</th><th>山顶气温</th>"
            "<th>山脚湿球</th><th>山腰湿球</th><th>山顶湿球</th>"
            "<th>山腰降水 mm</th><th>山脚雨 mm</th><th>山腰雨 mm</th><th>一致</th>"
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
                f"{QUALITY_ZH[item.quality]}</span> · 模式一致 {html.escape(item.agreement)}</h4>"
                f"{_band_table(item)}"
                f"{_model_table(item)}"
                f"<ul class='reasons'>{reasons}</ul>"
                f"<p class='hint'>{html.escape(QUALITY_HINT[item.quality])}</p>"
                "</article>"
            )
        sections.append(
            "<details class='resort'>"
            f"<summary><strong>{html.escape(resort.name_zh)}</strong> "
            f"{html.escape(resort.name_en)} · {html.escape(resort.region)} · "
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
            f"<td>{QUALITY_ZH[stats.quality]}</td>"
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
        "<thead><tr><th>海拔</th><th>该层判断</th><th>均温</th><th>最高温</th>"
        "<th>湿球均</th><th>湿球最高</th><th>降水 mm</th><th>原始雨 mm</th>"
        "<th>过滤雨 mm</th><th>降雪 cm*</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        "<p class='fine'>* 降雪厘米数仅供参考，Open-Meteo 雪水比接近固定 7:1。</p>"
    )


def _model_table(item: ResortDay) -> str:
    if not item.model_days:
        return "<p>无分模式数据。</p>"
    rows = []
    for model_day in item.model_days:
        mid = model_day.bands["mid"]
        source = "模式" if model_day.freezing_level_source == "model" else "估算"
        rows.append(
            "<tr>"
            f"<th>{html.escape(MODEL_LABELS.get(model_day.model, model_day.model))}</th>"
            f"<td>{QUALITY_ZH[model_day.quality]}</td>"
            f"<td>{_num(model_day.freezing_level_m, 0)}（{source}）</td>"
            f"<td>{_num(mid.t_mean)}</td>"
            f"<td>{_num(mid.tw_mean)}</td>"
            f"<td>{_num(mid.precip_mm)}</td>"
            f"<td>{_num(mid.rain_mm)}</td>"
            "</tr>"
        )
    return (
        "<div class='table-wrap'><table class='models'>"
        "<thead><tr><th>模式</th><th>判断</th><th>冻结高度</th>"
        "<th>山腰气温</th><th>山腰湿球</th><th>山腰降水</th><th>山腰过滤雨</th></tr></thead>"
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
  margin: 0; font-family: "PingFang SC", "Noto Sans SC", "Hiragino Sans GB",
    "Microsoft YaHei", sans-serif; background: #f4f1ea; color: #1f2933;
  line-height: 1.55;
}
main { max-width: 1180px; margin: 0 auto; padding: 28px 18px 64px; }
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
.summary td { min-width: 92px; }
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
