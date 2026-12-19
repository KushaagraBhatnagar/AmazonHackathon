"""Open-Meteo hourly forecast for the five stretch points (CONTRACT section 3).

One request covers all stretches (comma-separated coordinates), model ``best_match``, local time Asia/Kolkata.
Replies are cached in S3 because Open-Meteo limits daily calls per IP and a retry should not refetch.

A model file may ask for extra inputs with an optional ``forecast_requirements`` key::

    {"hourly": ["visibility"], "model_for": {"visibility": "ukmo_seamless"}}

``hourly`` adds variables to the main request; a variable listed in ``model_for`` is fetched from that model
in a second request and stored under its plain name (for example ``visibility``).
"""
from __future__ import annotations

import json
import logging
import urllib.parse
from typing import Any, Callable, Iterable

from . import config
from .util import http_get

log = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
BASE_HOURLY = ("temperature_2m", "dew_point_2m", "relative_humidity_2m", "cloud_cover", "cloud_cover_low")
Fetcher = Callable[[str], bytes]


def merge_requirements(models: Iterable[dict[str, Any]]) -> tuple[list[str], dict[str, str]]:
    """Collect extra hourly variables and per-variable models from all loaded model files."""
    hourly: list[str] = list(BASE_HOURLY)
    model_for: dict[str, str] = {}
    for m in models:
        req = m.get("forecast_requirements") or {}
        for var in req.get("hourly", []):
            if var not in hourly:
                hourly.append(var)
        model_for.update(req.get("model_for", {}))
    return hourly, model_for


def build_url(variables: list[str], model: str = "best_match") -> str:
    params = {
        "latitude": ",".join(f"{s.lat:.2f}" for s in config.STRETCHES),
        "longitude": ",".join(f"{s.lon:.2f}" for s in config.STRETCHES),
        "hourly": ",".join(variables),
        "models": model,
        "timezone": "Asia/Kolkata",
        "forecast_days": 3,
        "past_days": 1,
    }
    return f"{URL}?{urllib.parse.urlencode(params)}"


def _locations(body: bytes) -> list[dict[str, Any]]:
    """Open-Meteo returns a list for several coordinates and an object for one."""
    data = json.loads(body)
    if isinstance(data, dict) and data.get("error"):
        raise ValueError(f"Open-Meteo error: {data.get('reason')}")
    locations = data if isinstance(data, list) else [data]
    if len(locations) != len(config.STRETCHES):
        raise ValueError(f"expected {len(config.STRETCHES)} locations, got {len(locations)}")
    return locations


def fetch_forecast(models: Iterable[dict[str, Any]] = (),
                   fetch: Fetcher | None = None) -> dict[str, dict[str, Any]]:
    """Return ``{stretch_id: {"time": [...], <variable>: [...], "model": "best_match"}}``."""
    fetch = fetch or http_get
    hourly, model_for = merge_requirements(models)
    main_vars = [v for v in hourly if v not in model_for]
    out: dict[str, dict[str, Any]] = {}
    for stretch, loc in zip(config.STRETCHES, _locations(fetch(build_url(main_vars)))):
        h = loc.get("hourly") or {}
        out[stretch.id] = {"time": h.get("time", []), "model": "best_match",
                           **{v: h.get(v) for v in main_vars}}

    by_model: dict[str, list[str]] = {}
    for var, model in model_for.items():
        by_model.setdefault(model, []).append(var)
    for model, variables in by_model.items():
        try:
            extra = _locations(fetch(build_url(variables, model)))
        except Exception as exc:  # optional input: the model imputes it if missing
            log.warning("Open-Meteo %s fetch failed: %s", model, exc)
            continue
        for stretch, loc in zip(config.STRETCHES, extra):
            h = loc.get("hourly") or {}
            if h.get("time") == out[stretch.id]["time"]:
                for var in variables:
                    out[stretch.id][var] = h.get(var)
    return out


def cache_key(night: str, run: str) -> str:
    return f"forecast-cache/{night}/{run}.json"


def load_cached(s3: Any, bucket: str, night: str, runs: Iterable[str]) -> dict[str, Any] | None:
    """First cached forecast found for the night among ``runs`` (in order)."""
    for run in runs:
        try:
            obj = s3.get_object(Bucket=bucket, Key=cache_key(night, run))
            return json.loads(obj["Body"].read())
        except s3.exceptions.NoSuchKey:
            continue
        except Exception as exc:
            log.warning("forecast cache read failed for %s/%s: %s", night, run, exc)
    return None


def save_cached(s3: Any, bucket: str, night: str, run: str, forecast: dict[str, Any]) -> None:
    s3.put_object(Bucket=bucket, Key=cache_key(night, run), ContentType="application/json",
                  Body=json.dumps(forecast).encode())


def forecast_for_run(s3: Any, bucket: str | None, night: str, run: str, models: Iterable[dict[str, Any]],
                     fetch: Fetcher | None = None) -> tuple[dict[str, Any] | None, str]:
    """Forecast for a run and where it came from (``cache``, ``live``, ``stale-cache`` or ``none``).

    The 22:00 and 00:00 runs reuse the 18:00 forecast of the same night, as in training, where every run used
    the forecast issued the day before. A failed live fetch falls back to any cached forecast for the night.
    """
    order = [run] if run == "1800" else [run, "1800"]
    if bucket:
        cached = load_cached(s3, bucket, night, order)
        if cached is not None:
            return cached, "cache"
    try:
        live = fetch_forecast(models, fetch)
    except Exception as exc:
        log.warning("Open-Meteo fetch failed: %s", exc)
        stale = load_cached(s3, bucket, night, config.RUNS) if bucket else None
        return stale, ("stale-cache" if stale else "none")
    if bucket:
        save_cached(s3, bucket, night, run, live)
    return live, "live"
