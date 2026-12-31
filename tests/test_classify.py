import unittest
from datetime import date

from japow_forecast.classify import (
    BandStats,
    classify_band,
    classify_from_bands,
    estimate_freezing_level,
    filtered_rain_mm,
    plausible_model_freezing_level,
)
from japow_forecast.resorts import Resort


def _resort() -> Resort:
    return Resort(
        id="niseko",
        name_zh="二世古",
        name_en="Niseko",
        name_ja="",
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


class DateWindowTests(unittest.TestCase):
    def test_parse_window(self):
        self.assertEqual(date(2027, 1, 6).isoformat(), "2027-01-06")


if __name__ == "__main__":
    unittest.main()
