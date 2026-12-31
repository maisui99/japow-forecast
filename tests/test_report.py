import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from japow_forecast.classify import classify_forecast
from japow_forecast.report import render_html, write_report
from japow_forecast.resorts import load_config


class ReportTests(unittest.TestCase):
    def test_failed_fetch_does_not_invent_numbers(self):
        config = load_config()
        report = classify_forecast(
            config,
            series={},
            times=[],
            start=date(2027, 1, 6),
            end=date(2027, 1, 9),
            fetch_errors=["network down"],
        )
        html = render_html(
            config,
            report,
            fetch=None,
            fetched_at=datetime(2026, 12, 31, 3, 0, tzinfo=timezone.utc),
        )
        self.assertIn("未能取得可用的实时预报", html)
        self.assertIn("不编造数字", html)
        self.assertNotIn("干粉信号相对更稳", html)
        self.assertIn("7:1", html)

    def test_write_report_creates_file(self):
        config = load_config()
        report = classify_forecast(
            config, {}, [], date(2027, 1, 6), date(2027, 1, 6), ["offline"]
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.html"
            write_report(path, config, report, fetch=None)
            text = path.read_text(encoding="utf-8")
            self.assertIn("日本雪场雪质预测报告", text)
            self.assertIn("野泽温泉", text)
            self.assertIn("modelTabs", text)
            self.assertIn("SURF&amp;SNOW", text)


if __name__ == "__main__":
    unittest.main()
