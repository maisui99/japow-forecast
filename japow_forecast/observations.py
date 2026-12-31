"""Dated SURF&SNOW snapshots used as observed context, not as forecast input.

These figures were read from public SURF&SNOW pages on 2026-12-31.
They are not scraped at runtime. Re-check the linked pages before travel.
"""

from __future__ import annotations

SNAPSHOT_DATE = "2026-12-31"
SNAPSHOT_SOURCE = "https://surfsnow.jp/close/"

# resort_id -> observed fields shown in the HTML report
OBSERVATIONS = {
    "niseko": {
        "depth": "195 cm",
        "quality": "未标注",
        "status": "一部滑走可",
        "url": "https://surfsnow.jp/guide/htm/r0148s.htm",
    },
    "kiroro": {
        "depth": "240 cm",
        "quality": "未标注",
        "status": "全面滑走可",
        "url": "https://surfsnow.jp/guide/htm/r0030we.htm",
    },
    "hakkoda": {
        "depth": "无积雪数据",
        "quality": "未标注",
        "status": "オープン前",
        "url": "https://surfsnow.jp/guide/htm/r0694s.htm",
    },
    "geto": {
        "depth": "140 cm（前日比 −15）",
        "quality": "パウダースノー",
        "status": "全面滑走可",
        "url": "https://surfsnow.jp/close/",
    },
    "zao": {
        "depth": "35 cm（前日比 +5）",
        "quality": "新雪",
        "status": "一部滑走不可",
        "url": "https://surfsnow.jp/close/",
    },
    "kagura": {
        "depth": "90 cm",
        "quality": "新雪",
        "status": "一部滑走不可",
        "url": "https://surfsnow.jp/close/",
    },
    "akakura": {
        "depth": "90 cm（前日比 +10）",
        "quality": "パウダースノー",
        "status": "一部滑走不可",
        "url": "https://surfsnow.jp/close/",
    },
    "arai": {
        "depth": "123 cm（前日比 −4）",
        "quality": "湿雪",
        "status": "一部滑走可",
        "url": "https://surfsnow.jp/close/",
    },
    "nozawa": {
        "depth": "80 cm（前日比 −10）",
        "quality": "新雪",
        "status": "一部滑走可",
        "url": "https://surfsnow.jp/guide/htm/r0028s.htm",
    },
    "happo": {
        "depth": "200 cm",
        "quality": "パウダースノー",
        "status": "全面滑走可",
        "url": "https://surfsnow.jp/close/",
    },
}
