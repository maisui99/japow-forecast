"""Dated SURF&SNOW snapshots used as observed context, not as forecast input.

These figures were read from public SURF&SNOW pages on 2026-12-31.
They are not scraped at runtime. Re-check the linked pages before travel.
Status and snow-type labels are English translations of the Japanese page text.
"""

from __future__ import annotations

SNAPSHOT_DATE = "2026-12-31"
SNAPSHOT_SOURCE = "https://surfsnow.jp/close/"

# resort_id -> observed fields shown in the HTML report
OBSERVATIONS = {
    "niseko": {
        "depth": "195 cm",
        "quality": "Not listed",
        "status": "Partly open",
        "url": "https://surfsnow.jp/guide/htm/r0148s.htm",
    },
    "kiroro": {
        "depth": "240 cm",
        "quality": "Not listed",
        "status": "Fully open",
        "url": "https://surfsnow.jp/guide/htm/r0030we.htm",
    },
    "hakkoda": {
        "depth": "No depth reported",
        "quality": "Not listed",
        "status": "Not yet open",
        "url": "https://surfsnow.jp/guide/htm/r0694s.htm",
    },
    "geto": {
        "depth": "140 cm (15 cm less than the previous day)",
        "quality": "Powder",
        "status": "Fully open",
        "url": "https://surfsnow.jp/close/",
    },
    "zao": {
        "depth": "35 cm (5 cm more than the previous day)",
        "quality": "New snow",
        "status": "Some runs closed",
        "url": "https://surfsnow.jp/close/",
    },
    "kagura": {
        "depth": "90 cm",
        "quality": "New snow",
        "status": "Some runs closed",
        "url": "https://surfsnow.jp/close/",
    },
    "akakura": {
        "depth": "90 cm (10 cm more than the previous day)",
        "quality": "Powder",
        "status": "Some runs closed",
        "url": "https://surfsnow.jp/close/",
    },
    "arai": {
        "depth": "123 cm (4 cm less than the previous day)",
        "quality": "Wet snow",
        "status": "Partly open",
        "url": "https://surfsnow.jp/close/",
    },
    "nozawa": {
        "depth": "80 cm (10 cm less than the previous day)",
        "quality": "New snow",
        "status": "Partly open",
        "url": "https://surfsnow.jp/guide/htm/r0028s.htm",
    },
    "happo": {
        "depth": "200 cm",
        "quality": "Powder",
        "status": "Fully open",
        "url": "https://surfsnow.jp/close/",
    },
}
