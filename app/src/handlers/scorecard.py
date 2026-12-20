"""10:00 IST scorecard: compare the night's alert levels with what the airports reported.

Truth per station: dense fog if any report between 00:00 and 10:00 IST had visibility <= 202 m. The 00:00 run's
model targets 01:00-10:00 IST, so its outcome is judged on that window (``dense_01_10``). A station's
forecast for a run is the highest level among the stretches scored from it. WATCH and LIKELY count as a warning.
Event: ``{}`` for the night that just ended, or ``{"night": "YYYY-MM-DD"}`` to rescore a past night.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
from typing import Any

from kohra import aws, config, metar
from kohra.store import Store
from kohra.util import IST, iso_utc, parse_night, parse_utc, season_for, utcnow

log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

RANK = {"CLEAR": 0, "DEESCALATED": 0, "WATCH": 1, "LIKELY": 2}
_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def observed_min_vis(obs: list[dict[str, Any]], station: str, night: dt.date,
                     start_hour: int = 0) -> float | None:
    """Lowest visibility reported by a station from ``start_hour`` to 10:00 IST of the night (None if no report)."""
    midnight = dt.datetime(night.year, night.month, night.day, tzinfo=IST)
    start, end = midnight + dt.timedelta(hours=start_hour), midnight + dt.timedelta(hours=10)
    vis = [o["vis_m"] for o in obs
           if o["station"] == station and o.get("vis_m") is not None and start <= parse_utc(o["time"]) <= end]
    return min(vis) if vis else None


def station_levels(results: list[dict[str, Any]], station: str) -> dict[str, str]:
    """Highest level per run among the stretches scored from the station."""
    levels: dict[str, str] = {}
    for r in results:
        if r.get("station") != station:
            continue
        current = levels.get(r["run"])
        if current is None or RANK[r["level"]] > RANK[current]:
            levels[r["run"]] = r["level"]
    return levels


def outcome(level: str | None, dense: bool) -> str | None:
    if level is None:
        return None
    warned = level in ("WATCH", "LIKELY")
    if dense:
        return "HIT" if warned else "MISS"
    return "FALSE_ALARM" if warned else "CORRECT_NEGATIVE"


def totals(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Contingency counts and POD / FAR / CSI per run over all scored nights (None when undefined)."""
    out: dict[str, dict[str, float]] = {}
    for run in config.RUNS:
        counts = {"HIT": 0, "MISS": 0, "FALSE_ALARM": 0, "CORRECT_NEGATIVE": 0}
        for row in rows:
            o = row.get(f"outcome_{run}")
            if o in counts:
                counts[o] += 1
        h, m, fa, cn = counts["HIT"], counts["MISS"], counts["FALSE_ALARM"], counts["CORRECT_NEGATIVE"]
        out[run] = {"hits": h, "misses": m, "false_alarms": fa, "correct_negatives": cn,
                    "pod": round(h / (h + m), 3) if h + m else None,
                    "far": round(fa / (h + fa), 3) if h + fa else None,
                    "csi": round(h / (h + m + fa), 3) if h + m + fa else None}
    return out


def score_night(night: dt.date, obs: list[dict[str, Any]], results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for station in config.STATIONS:
        min_vis = observed_min_vis(obs, station, night)
        levels = station_levels(results, station)
        if min_vis is None or not levels:
            continue
        dense = min_vis <= config.DENSE_FOG_M
        late_min = observed_min_vis(obs, station, night, start_hour=1)
        dense_01_10 = late_min is not None and late_min <= config.DENSE_FOG_M
        row: dict[str, Any] = {"night": night.isoformat(), "station": station,
                               "extrapolated": station in config.EXTRAPOLATED_STATIONS,
                               "observed_min_vis_m": round(min_vis), "dense": dense, "dense_01_10": dense_01_10,
                               "levels": levels}
        for run in config.RUNS:
            row[f"outcome_{run}"] = outcome(levels.get(run), dense_01_10 if run == "0000" else dense)
        rows.append(row)
    return rows


def last_ended_night(now: dt.datetime) -> dt.date:
    """The most recent night whose 00:00-10:00 IST window is over (night D ends at 10:00 IST on D)."""
    local = now.astimezone(IST)
    return local.date() if local.hour >= 10 else local.date() - dt.timedelta(days=1)


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    now = utcnow()
    ended = last_ended_night(now)
    night = parse_night((event or {}).get("night")) or ended
    if night > ended:
        log.info("scorecard skipped: night %s has not ended yet", night)
        return {"skipped": True, "night": night.isoformat(), "reason": "night not over"}
    hours = max(36, int((now - dt.datetime(night.year, night.month, night.day, tzinfo=IST)
                         ).total_seconds() // 3600) + 12)
    obs, feed = metar.fetch_observations(now, hours=hours)
    _, results = store().night_runs(night)
    season = season_for(night)

    rows = score_night(night, obs, results)
    for row in rows:
        store().put_scorecard_night(season, row)
    all_rows = store().scorecard_nights(season)
    season_totals = totals(all_rows)
    store().put_scorecard_totals(season, season_totals, iso_utc(now))
    store().audit("SCORECARD_UPDATED", "system", None,
                  {"night": night.isoformat(), "rows": len(rows), "feed": feed.get("source")})

    bucket = config.env("DATA_BUCKET")
    if bucket:
        aws.client("s3").put_object(Bucket=bucket, Key=f"scorecard/{season}/{night.isoformat()}.json",
                                    ContentType="application/json",
                                    Body=json.dumps({"rows": rows, "totals": season_totals}).encode())
    log.info("scorecard for %s: %s", night, rows)
    return {"night": night.isoformat(), "rows": rows, "totals": season_totals}
