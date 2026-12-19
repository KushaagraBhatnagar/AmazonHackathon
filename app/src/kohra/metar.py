"""Live airport reports (METAR) for VIDP and VIAG, normalised to CONTRACT section 2.

Primary feed: aviationweather.gov data API (JSON; about 10 minutes from report to availability).
Fallback feed: Iowa Environmental Mesonet (IEM) ASOS CSV, the source the models were trained on.
Both are merged when the primary is stale or fails, so a run always uses the freshest report available (P1, P10).
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import logging
import re
import urllib.parse
from typing import Any, Callable

from . import config
from .features import obs_from_iem_row
from .util import UTC, http_get, iso_utc, parse_utc

log = logging.getLogger(__name__)

AWC_URL = "https://aviationweather.gov/api/data/metar"
IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
SM_TO_M = 1609.344
INHG_TO_HPA = 33.8639
MAX_VIS_M = 10000.0
_RAW_VIS = re.compile(r"\s(\d{4})(?:NDV)?\s")

Fetcher = Callable[[str], bytes]


# ---------------------------------------------------------------- conversions


def visibility_m(visib: Any, raw: str | None = None) -> float | None:
    """Convert aviationweather ``visib`` (statute miles, "10+", "6+") to metres.

    A value ending in "+" means "this or more", i.e. the top of the scale, so it becomes 10 000 m.
    When ``visib`` is missing, the raw METAR's 4-digit metre group or CAVOK is used instead.
    """
    if isinstance(visib, str):
        text = visib.strip()
        if text.endswith("+"):
            return MAX_VIS_M
        try:
            visib = float(text)
        except ValueError:
            visib = None
    if isinstance(visib, (int, float)):
        return min(float(visib) * SM_TO_M, MAX_VIS_M) if visib < 10 else MAX_VIS_M
    if raw:
        if "CAVOK" in raw:
            return MAX_VIS_M
        m = _RAW_VIS.search(raw)
        if m:
            value = float(m.group(1))
            return MAX_VIS_M if value >= 9999 else value
    return None


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _awc_time(rec: dict[str, Any]) -> str | None:
    """Observation time from ``obsTime`` (epoch seconds) or ``reportTime`` (ISO or 'YYYY-MM-DD HH:MM:SS')."""
    if isinstance(rec.get("obsTime"), (int, float)):
        return iso_utc(dt.datetime.fromtimestamp(rec["obsTime"], UTC))
    text = rec.get("reportTime")
    if not text:
        return None
    return iso_utc(parse_utc(str(text).replace(" ", "T")))


def _pressure_hpa(altim: Any) -> float | None:
    """aviationweather gives ``altim`` in hPa; values below 40 are inches of mercury."""
    value = _num(altim)
    if value is None:
        return None
    return value * INHG_TO_HPA if value < 40 else value


def normalise_awc(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalise aviationweather.gov JSON records; records without a station or time are skipped."""
    out = []
    for rec in records:
        station, time = rec.get("icaoId"), _awc_time(rec)
        if not station or not time:
            continue
        wdir = rec.get("wdir")
        out.append({
            "station": station,
            "time": time,
            "vis_m": visibility_m(rec.get("visib"), rec.get("rawOb")),
            "temp_c": _num(rec.get("temp")),
            "dewpt_c": _num(rec.get("dewp")),
            "wind_kt": _num(rec.get("wspd")),
            "wind_dir_deg": _num(wdir) if wdir != "VRB" else None,
            "pressure_hpa": _pressure_hpa(rec.get("altim")),
            "wx": (rec.get("wxString") or "").strip(),
            "source": "awc",
        })
    return out


def normalise_iem_csv(text: str) -> list[dict[str, Any]]:
    """Normalise an IEM ASOS ``onlycomma`` CSV export."""
    lines = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    rows = csv.DictReader(io.StringIO("\n".join(lines)))
    return [obs_from_iem_row(r) for r in rows if r.get("station") and r.get("valid")]


# ---------------------------------------------------------------- fetching


def awc_url(stations: tuple[str, ...], hours: int) -> str:
    query = urllib.parse.urlencode({"ids": ",".join(stations), "format": "json", "hours": hours})
    return f"{AWC_URL}?{query}"


def iem_url(stations: tuple[str, ...], start: dt.date, end: dt.date) -> str:
    """IEM request for [start, end) in UTC dates, METAR and SPECI reports."""
    params: list[tuple[str, Any]] = [("station", s) for s in stations]
    params += [("data", d) for d in ("tmpf", "dwpf", "sknt", "drct", "vsby", "alti", "wxcodes")]
    params += [
        ("year1", start.year), ("month1", start.month), ("day1", start.day),
        ("year2", end.year), ("month2", end.month), ("day2", end.day),
        ("tz", "Etc/UTC"), ("format", "onlycomma"), ("missing", "M"),
        ("report_type", 3), ("report_type", 4),
    ]
    return f"{IEM_URL}?{urllib.parse.urlencode(params)}"


def fetch_awc(hours: int, fetch: Fetcher | None = None) -> list[dict[str, Any]]:
    body = (fetch or http_get)(awc_url(config.STATIONS, hours))
    data = json.loads(body or b"[]")
    return normalise_awc(data if isinstance(data, list) else [])


def fetch_iem(now: dt.datetime, hours: int, fetch: Fetcher | None = None) -> list[dict[str, Any]]:
    start = (now - dt.timedelta(hours=hours)).date()
    end = now.date() + dt.timedelta(days=1)
    return normalise_iem_csv((fetch or http_get)(iem_url(config.STATIONS, start, end)).decode("utf-8", "replace"))


# ---------------------------------------------------------------- freshness and merge


def latest_age_min(obs: list[dict[str, Any]], station: str, now: dt.datetime) -> float | None:
    """Minutes since the latest report of a station (None when there is none)."""
    times = [parse_utc(o["time"]) for o in obs if o["station"] == station and parse_utc(o["time"]) <= now]
    return (now - max(times)).total_seconds() / 60.0 if times else None


def is_stale(age_min: float | None, station: str = "VIDP") -> bool:
    """True when a station has no report or its latest one is older than that station allows."""
    return age_min is None or age_min > config.stale_after_min(station)


def merge(primary: list[dict[str, Any]], fallback: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Union of both feeds, one report per (station, time); the primary wins on duplicates."""
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for o in fallback + primary:
        seen[(o["station"], o["time"])] = o
    return sorted(seen.values(), key=lambda o: (o["station"], o["time"]))


def feed_status(obs: list[dict[str, Any]], now: dt.datetime, sources: list[str]) -> dict[str, Any]:
    """Freshness summary. ``stale`` is true when any station is late for its own reporting interval;
    ``latest_obs_age_min`` is the age of the newest report across stations (what the screen shows)."""
    ages = {s: latest_age_min(obs, s, now) for s in config.STATIONS}
    known = [a for a in ages.values() if a is not None]
    newest = min(known) if known else None
    stale_stations = [s for s, a in ages.items() if is_stale(a, s)]
    return {
        "source": "+".join(sources) if sources else "none",
        "latest_obs_age_min": round(newest) if newest is not None else None,
        "stale": bool(stale_stations),
        "stale_stations": stale_stations,
        "stations": {s: (round(a) if a is not None else None) for s, a in ages.items()},
    }


def fetch_observations(now: dt.datetime, hours: int = 36,
                       fetch: Fetcher | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch reports for both stations: aviationweather first, IEM when it fails or is stale."""
    sources: list[str] = []
    primary: list[dict[str, Any]] = []
    try:
        primary = fetch_awc(hours, fetch)
        sources.append("awc")
    except Exception as exc:  # network, HTTP or JSON error: try the fallback
        log.warning("aviationweather.gov fetch failed: %s", exc)

    if any(is_stale(latest_age_min(primary, s, now), s) for s in config.STATIONS):
        try:
            fallback = fetch_iem(now, hours, fetch)
            sources.append("iem")
            primary = merge(primary, fallback)
        except Exception as exc:
            log.warning("IEM fetch failed: %s", exc)

    obs = [o for o in primary if parse_utc(o["time"]) <= now]
    return obs, feed_status(obs, now, sources)
