# japow-forecast

日本滑雪场雪质预测工具。读取 [Open-Meteo](https://open-meteo.com/) 的多模式预报，按山脚、山腰、山顶三个海拔，判断窗口期内每天更可能是干粉、中等粉雪、上干下湿、湿雪，还是雨雪，并生成一份可本地打开的简体中文 HTML 报告。

English: a small open-source tool that fetches Open-Meteo multi-model forecasts for Japanese ski resorts and writes a self-contained HTML snow-quality report. No API key is required.

## 能做什么

- 默认覆盖 10 个雪场：野泽温泉、二世古、妙高赤仓、乐天新井、神乐、夏油高原、八甲田、喜乐乐、白马八方、藏王温泉。
- 每个雪场请求三个海拔：山脚、山腰、山顶。坐标和海拔写在 [`resorts.json`](resorts.json)，可自行修改。
- 同时比较 Best Match、ECMWF IFS、GFS、JMA。
- 输出单文件 HTML，不依赖外部 JS/CSS。
- 支持用命令行改日期和输出路径。

示例报告（2027-01-06 至 2027-01-09）：

- [`index.html`](index.html)，副本在 [`reports/2027-01-06_2027-01-09.html`](reports/2027-01-06_2027-01-09.html)：单独整理的完整报告，**不是**由本工具生成。
- [`reports/2027-01-06_2027-01-09.json`](reports/2027-01-06_2027-01-09.json)：本工具对同一窗口的分类结果。

两者的判断规则和抓取时间不同，个别日期的结论会不一致，例如夏油高原和藏王温泉的 1 月 8 日、9 日。

## 安装

需要 Python 3.10 或更新版本。只使用标准库。

```bash
git clone https://github.com/maisui99/japow-forecast.git
cd japow-forecast
python3 -m japow_forecast --help
```

可选安装为命令：

```bash
python3 -m pip install -e .
japow-forecast --help
```

## 用法

生成指定日期的报告：

```bash
python3 -m japow_forecast --start 2027-01-06 --end 2027-01-09 --out report.html
```

不传日期时，默认从日本当天起共 4 天，输出 `report.html`。

其他选项：

```bash
python3 -m japow_forecast --start 2027-01-06 --end 2027-01-09 \
  --out report.html \
  --resorts resorts.json \
  --json-out reports/summary.json
```

加上 `--index` 会把同一份报告再写到 `index.html`，也就是站点首页，**会覆盖现有首页**。要写到别处，用 `--index 路径`。

Open-Meteo 免费预报大约覆盖未来 16 天。超出时效或网络失败时，报告会写明无法获取，不会编造数字。

## 方法

判断只使用日间滑雪时段，默认日本时间 08:00–16:00。每个雪场、每一天综合这些量：

1. 山脚、山腰、山顶的气温和湿球温度
2. 冻结高度相对三个海拔的位置
3. 降水，以及经过过滤的降雨信号
4. ECMWF、GFS、JMA、Best Match 是否一致

经验规则可以概括为：

- **干粉**：山腰和山顶明显低于冰点（山腰气温大约 ≤ −6°C，或湿球明显低于约 −5°C），冻结高度低于山脚，且无可信降雨。
- **中等粉雪**：仍在冰点以下，但温度更温和。
- **上干下湿**：冻结高度介于山脚和山腰之间，或山脚接近/高于 0°C，而山上仍冷。
- **湿雪**：正在滑的海拔上，湿球温度接近 0°C。
- **雨雪**：该海拔湿球高于 0°C 且有降水，或过滤后仍有可信降雨。

报告会列出每次判断背后的冻结高度、气温、湿球和降水，便于核对。

冻结高度：GFS 与 Best Match 通常提供该字段；ECMWF、JMA 在 Open-Meteo 中经常为空。GFS 还会偶发报出 0 m，即使山上明显低于冰点。遇到缺失或明显不可信的值时，工具改用三个海拔的气温估算冻结高度。

降雨：Open-Meteo 的 `rain` 字段在寒冷高海拔可能出现很小的虚假数值。湿球明显低于 0°C 时，这些小雨量会被忽略。

## 局限

- **不要用 Open-Meteo 的雪水比区分干粉和湿雪。** 该接口的降雪量基本是降水量按约 0.7 cm 雪 / 1 mm 水换算，文档也写明 7 cm 雪 ≈ 10 mm 水。即便二世古气温 −10°C，这个比值也几乎总是约 7:1。本工具因此完全不把雪水比当作干湿依据。报告里的降雪厘米数只作参考。
- 这是数值模式预报，不是雪场实测，也不能代替雪崩或开放信息。
- 山区网格会平滑地形，局地风吹雪、压雪和日照无法从这些字段还原。
- JMA MSM 大约只有 4 天。更远的日期上，JMA 序列主要是较粗的 GSM。
- 免费接口有调用频率限制，请勿高频刷新。

现场雪质可对照 [SURF&SNOW](https://surfsnow.jp/) 的雪场报告。本仓库不抓取该站。

## 数据来源

- 预报：[Open-Meteo Weather Forecast API](https://open-meteo.com/en/docs)，数据许可 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。请保留 “Weather data by Open-Meteo.com” 署名。
- 原始模式包括 ECMWF IFS、NOAA GFS、日本气象厅 JMA 等。
- 雪场坐标与海拔来自公开雪场资料、Wikipedia、Skipedia、Powderhounds 和 OpenStreetMap 一带的公开数字，均为近似值。

## 开发

```bash
python3 -m unittest discover -s tests -v
```

## 许可

代码以 [MIT](LICENSE) 发布。天气数据仍遵循 Open-Meteo 与各气象机构的许可。
