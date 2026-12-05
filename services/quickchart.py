"""QuickChart (https://quickchart.io) - free chart images, no API key.

Called from the backend with a timeout. Results are cached in memory so the
same chart is not requested again until the class's scores change.
"""
import hashlib
import json
import time

import requests

from exceptions import ChartServiceError

QUICKCHART_URL = "https://quickchart.io/chart"
TIMEOUT_SECONDS = 5
CACHE_TTL_SECONDS = 60 * 60
_cache = {}


def distribution_config(distribution, title):
    labels = list(distribution.keys())
    values = list(distribution.values())
    colors = ["#c9a400" if label != "5.00" else "#b42318" for label in labels]
    return {
        "type": "bar",
        "data": {"labels": labels, "datasets": [{"label": "Students", "data": values,
                                                 "backgroundColor": colors}]},
        "options": {
            "plugins": {"legend": {"display": False},
                        "title": {"display": True, "text": title}},
            "scales": {"y": {"beginAtZero": True, "ticks": {"precision": 0}},
                       "x": {"title": {"display": True, "text": "Transmuted grade"}}},
        },
    }


def _cache_key(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def clear_cache():
    _cache.clear()


def get_chart_png(config, width=640, height=320):
    key = _cache_key([config, width, height])
    cached = _cache.get(key)
    if cached and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    payload = {"chart": config, "width": width, "height": height,
               "format": "png", "backgroundColor": "white", "version": "4"}
    try:
        res = requests.post(QUICKCHART_URL, json=payload, timeout=TIMEOUT_SECONDS)
        res.raise_for_status()
    except requests.RequestException as exc:
        raise ChartServiceError("Chart service is unavailable right now") from exc
    if not res.headers.get("Content-Type", "").startswith("image/"):
        raise ChartServiceError("Chart service returned something that is not an image")
    _cache[key] = (time.time(), res.content)
    return res.content
