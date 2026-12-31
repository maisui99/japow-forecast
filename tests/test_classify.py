import unittest
from datetime import date

from japow_forecast.classify import (
    BandStats,
    apply_fresh_snow,
    classify_band,
    classify_from_bands,
    classify_resort_day,
    estimate_freezing_level,
    filtered_rain_mm,
    fresh_snow_mm,
    plausible_model_freezing_level,
)
from japow_forecast.resorts import Resort, load_config


def _resort() -> Resort:
    return Resort(
        id="niseko",
        name_en="Niseko",
        region="",
        lat=42.86,
        lon=140.70,
        base_m=260,
        mid_m=730,
        top_m=1200,
    )


def _band(elev, t, tw, precip=1.0, rain=0.0, t_max=None, tw_max=None) -> BandStats:
    stats = BandStats(
        elevation_m=elev,
        t_mean=t,
        t_max=t if t_max is None else t_max,
        tw_mean=tw,
        tw_max=tw if tw_max is None else tw_max,
        precip_mm=precip,
        rain_mm_raw=rain,
        rain_mm=rain,
        snowfall_cm=precip * 0.7,
        hours=9,
    )
    stats.quality = classify_band(stats)
    return stats


class ClassifyTests(unittest.TestCase):
    def test_dry_powder_when_cold_and_freezing_level_below_base(self):
        resort = _resort()
        bands = {
            "base": _band(260, -8.0, -9.5),
            "mid": _band(730, -11.0, -12.5),
            "top": _band(1200, -14.0, -15.0),
        }
        self.assertEqual(classify_from_bands(bands, -200, resort), "dry_powder")

    def test_dry_powder_allows_milder_base_if_freezing_level_is_below_base(self):
        resort = _resort()
        bands = {
            "base": _band(260, -2.4, -3.6),
            "mid": _band(730, -7.2, -8.3),
            "top": _band(1200, -11.0, -12.0),
        }
        self.assertEqual(classify_from_bands(bands, 80, resort), "dry_powder")

    def test_medium_powder_when_below_freezing_but_milder(self):
        resort = _resort()
        bands = {
            "base": _band(260, -2.5, -3.8),
            "mid": _band(730, -4.2, -4.6),
            "top": _band(1200, -6.0, -6.5),
        }
        self.assertEqual(classify_from_bands(bands, 80, resort), "medium_powder")

    def test_upper_dry_base_wet(self):
        resort = _resort()
        bands = {
            "base": _band(260, 1.2, -0.4, rain=0.8, t_max=2.0, tw_max=0.2),
            "mid": _band(730, -4.5, -6.0),
            "top": _band(1200, -7.5, -8.8),
        }
        self.assertEqual(classify_from_bands(bands, 480, resort), "upper_dry_base_wet")

    def test_wet_snow_near_zero_wet_bulb(self):
        band = _band(730, -0.4, -0.8, precip=2.0)
        self.assertEqual(classify_band(band), "wet_snow")

    def test_rain_risk_when_wet_bulb_above_zero(self):
        band = _band(730, 1.8, 0.6, precip=3.0, rain=2.4, t_max=2.5, tw_max=1.1)
        self.assertEqual(classify_band(band), "rain_mix")

    def test_stray_rain_ignored_when_wet_bulb_cold(self):
        self.assertEqual(filtered_rain_mm(0.2, 0.4, -6.0, -4.0), 0.0)
        self.assertGreater(filtered_rain_mm(1.2, 1.5, 0.4, 1.6), 0.0)

    def test_freezing_level_interpolation(self):
        fl = estimate_freezing_level(
            {"base": 500, "mid": 1000, "top": 1500},
            {"base": 2.0, "mid": -1.0, "top": -4.0},
        )
        self.assertIsNotNone(fl)
        self.assertGreater(fl, 500)
        self.assertLess(fl, 1000)

    def test_gfs_zero_freezing_level_rejected_when_cold(self):
        self.assertFalse(
            plausible_model_freezing_level(0.0, -250.0, {"base": -8.0, "mid": -11.0, "top": -14.0})
        )

    def test_slr_not_needed_for_quality(self):
        # Same temperatures, different snowfall amounts must not change the call.
        cold = _band(730, -10.0, -11.5, precip=2.0)
        cold.snowfall_cm = 1.4
        colder_snow = _band(730, -10.0, -11.5, precip=2.0)
        colder_snow.snowfall_cm = 20.0
        self.assertEqual(classify_band(cold), classify_band(colder_snow))
        self.assertEqual(classify_band(cold), "dry_powder")

    def test_little_new_snow_is_not_powder(self):
        self.assertEqual(apply_fresh_snow("dry_powder", 0.1), "cold_dry")
        self.assertEqual(apply_fresh_snow("medium_powder", 1.4), "dry_snow")
        self.assertEqual(apply_fresh_snow("dry_powder", 3.0), "dry_powder")
        self.assertEqual(apply_fresh_snow("dry_powder", None), "cold_dry")
        self.assertEqual(apply_fresh_snow("wet_snow", 0.1), "wet_snow")

    def test_fresh_snow_window_sums_previous_evening_through_16(self):
        times = []
        precip = []
        for hour in range(24):
            times.append(f"2027-01-07T{hour:02d}:00")
            precip.append(0.0)
        for hour in range(17):
            times.append(f"2027-01-08T{hour:02d}:00")
            precip.append(0.1 if hour == 16 else 0.0)
        total, hours = fresh_snow_mm(precip, times, date(2027, 1, 8), 16)
        self.assertEqual(hours, 24)
        self.assertEqual(total, 0.1)


def _hourly(times, temp, precip):
    return {
        "temperature_2m": [temp] * len(times),
        "wet_bulb_temperature_2m": [temp - 1.5] * len(times),
        "precipitation": [precip] * len(times),
        "rain": [0.0] * len(times),
        "snowfall": [precip * 0.7] * len(times),
        "freezing_level_height": [None] * len(times),
    }


def _series(times, temps, precip, copies=None):
    copies = copies or {}
    series = {}
    for band, temp in temps.items():
        series[band] = {}
        for model, model_temp in (
            ("best_match", temps[band] - 0.2),
            ("ecmwf_ifs", temps[band]),
            ("gfs_seamless", temps[band] - 0.4),
            ("jma_seamless", temps[band] + 0.3),
        ):
            source = copies.get(model, model)
            source_temp = {
                "best_match": temps[band] - 0.2,
                "ecmwf_ifs": temps[band],
                "gfs_seamless": temps[band] - 0.4,
                "jma_seamless": temps[band] + 0.3,
            }[source]
            series[band][model] = _hourly(times, source_temp, precip)
    return series


class ResortDayTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config()
        self.resort = next(item for item in self.config.resorts if item.id == "zao")
        self.times = [
            f"2027-01-{day:02d}T{hour:02d}:00"
            for day in (7, 8)
            for hour in range(24)
        ]
        self.temps = {"base": -4.0, "mid": -8.0, "top": -11.0}

    def test_copied_best_match_is_not_an_independent_vote(self):
        series = _series(self.times, self.temps, 0.4, copies={"best_match": "ecmwf_ifs"})
        result = classify_resort_day(
            self.config, self.resort, series, self.times, date(2027, 1, 8)
        )
        self.assertEqual(result.duplicate_of, "ecmwf_ifs")
        self.assertEqual(result.models_used, 3)
        self.assertTrue(result.agreement.endswith("/3"))
        best = next(item for item in result.model_days if item.model == "best_match")
        self.assertFalse(best.counted)

    def test_independent_best_match_still_counts(self):
        series = _series(self.times, self.temps, 0.4)
        result = classify_resort_day(
            self.config, self.resort, series, self.times, date(2027, 1, 8)
        )
        self.assertIsNone(result.duplicate_of)
        self.assertEqual(result.models_used, 4)
        self.assertTrue(result.agreement.endswith("/4"))

    def test_cold_day_with_trace_snow_is_cold_dry(self):
        series = _series(self.times, self.temps, 0.1 / 24)
        result = classify_resort_day(
            self.config, self.resort, series, self.times, date(2027, 1, 8)
        )
        self.assertEqual(result.quality, "cold_dry")
        self.assertIsNotNone(result.fresh_snow_mm)
        self.assertLess(result.fresh_snow_mm, 3.0)

    def test_cold_day_with_enough_snow_stays_dry_powder(self):
        series = _series(self.times, self.temps, 0.4)
        result = classify_resort_day(
            self.config, self.resort, series, self.times, date(2027, 1, 8)
        )
        self.assertEqual(result.quality, "dry_powder")
        self.assertGreaterEqual(result.fresh_snow_mm, 3.0)


class DateWindowTests(unittest.TestCase):
    def test_parse_window(self):
        self.assertEqual(date(2027, 1, 6).isoformat(), "2027-01-06")


if __name__ == "__main__":
    unittest.main()
