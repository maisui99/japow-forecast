# japow-forecast

Snow-quality forecast for Japanese ski resorts. The tool reads multi-model forecasts from [Open-Meteo](https://open-meteo.com/), checks base, mid-mountain, and top elevations, and classifies each day as dry powder, medium powder, dry above and wet below, wet snow, or rain or mixed. It writes a self-contained English HTML report that opens locally.

## What it does

- Covers 12 resorts by default: Nozawa Onsen, Niseko, Myoko Akakura, Lotte Arai, Kagura, Geto Kogen, Hakkoda, Kiroro, Hakuba Happo-One, Zao Onsen, Appi Kogen, and Shiga Kogen. Shiga Kogen is one forecast point for an interconnected area; the coordinates are Ichinose, and the elevations span the resort-wide low and high points.
- Requests three elevations for each resort: base, mid, and top. Coordinates and elevations live in [`resorts.json`](resorts.json) and can be edited.
- Compares Best Match, ECMWF IFS, GFS, and JMA.
- Writes a single HTML file with no external JavaScript or CSS.
- Accepts dates and an output path on the command line.

Sample report for 2027-01-01 to 2027-01-09: site homepage [`index.html`](index.html), with a copy at [`reports/2027-01-01_2027-01-09.html`](reports/2027-01-01_2027-01-09.html) and the classification JSON at [`reports/2027-01-01_2027-01-09.json`](reports/2027-01-01_2027-01-09.json). This committed report is output from this tool.

GitHub Pages publishes the homepage from the `main` branch.

## Install

Python 3.10 or newer. Standard library only.

```bash
git clone https://github.com/maisui99/japow-forecast.git
cd japow-forecast
python3 -m japow_forecast --help
```

Optional install as a command:

```bash
python3 -m pip install -e .
japow-forecast --help
```

## Usage

Generate a report for a date window:

```bash
python3 -m japow_forecast --start 2027-01-01 --end 2027-01-09 --out report.html
```

With no dates, the default window is 4 days starting on the current Japan date, written to `report.html`.

Other options:

```bash
python3 -m japow_forecast --start 2027-01-01 --end 2027-01-09 \
  --out report.html \
  --resorts resorts.json \
  --json-out reports/summary.json
```

`--index` also writes the same report to `index.html`, the site homepage, and **overwrites the current homepage**. Use `--index path` to write somewhere else.

The free Open-Meteo forecast covers about 16 days. Outside that range, or if the network fails, the report says the forecast could not be fetched and does not invent numbers.

## Method

Classification uses only daytime skiing hours, default 08:00–16:00 Japan time. For each resort and day the tool combines:

1. Base, mid, and top air temperature and wet-bulb temperature
2. Freezing level relative to those three elevations
3. Precipitation, and a filtered rain signal
4. Whether ECMWF, GFS, JMA, and Best Match agree

The rules can be summarized as:

- **Dry powder**: mid and top are clearly below freezing (mid temperature about ≤ −6°C, or wet-bulb clearly below about −5°C), the freezing level is below the base, and there is no credible rain.
- **Medium powder**: still below freezing, but milder.
- **Dry above, wet below**: the freezing level sits between base and mid, or the base is near or above 0°C while the mountain stays cold.
- **Wet snow**: at the elevations being skied, wet-bulb temperature is near 0°C.
- **Rain or mixed**: wet-bulb at that elevation is above 0°C and there is precipitation, or credible rain remains after filtering.

The report lists the freezing level, temperature, wet-bulb, and precipitation behind each call.

Freezing level: GFS and Best Match usually provide the field. ECMWF and JMA often leave it empty on Open-Meteo. GFS also sometimes reports 0 m even when the mountain is clearly below freezing. When the value is missing or clearly implausible, the tool estimates the freezing level from the three elevation temperatures.

Rain: Open-Meteo's `rain` field can show small false values at cold high elevations. When wet-bulb is clearly below 0°C, those small amounts are ignored.

## Limits

- **Do not use Open-Meteo's snow-to-liquid ratio to separate dry powder from wet snow.** Snowfall from this API is essentially precipitation converted at about 0.7 cm of snow per 1 mm of water. The docs also state 7 cm of snow ≈ 10 mm of water. Even at −10°C in Niseko, the ratio stays near 7:1. This tool does not use the ratio as a dry/wet signal. Snowfall centimetres in the report are reference only.
- This is a numerical model forecast, not a resort measurement, and it is not a substitute for avalanche or lift-status information.
- Mountain grids smooth terrain. Local wind loading, grooming, and sun exposure cannot be recovered from these fields.
- JMA MSM reaches about 4 days. Beyond that, the JMA series is mainly the coarser GSM.
- The free API has rate limits. Do not refresh it at high frequency.

On-site snow can be compared with [SURF&SNOW](https://surfsnow.jp/) resort reports. This repository does not scrape that site. The sample report shows a dated snapshot of public pages, translated into English.

## Data sources

- Forecast: [Open-Meteo Weather Forecast API](https://open-meteo.com/en/docs), data license [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the credit “Weather data by Open-Meteo.com”.
- Underlying models include ECMWF IFS, NOAA GFS, and the Japan Meteorological Agency JMA, among others.
- Resort coordinates and elevations are approximate figures from public resort information, Wikipedia, Skipedia, Powderhounds, and OpenStreetMap.

## Development

```bash
python3 -m unittest discover -s tests -v
```

## License

Code is released under the [MIT](LICENSE) license. Weather data remains under the Open-Meteo and agency licenses.
