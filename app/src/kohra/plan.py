"""Assemble the Plan response (CONTRACT section 7) from stored run results."""
from __future__ import annotations

import datetime as dt
from typing import Any

from . import config

LATEST_KEYS = ("run", "issued_at", "p", "level", "prev_level", "onset_tag", "obs_missing", "obs_age_min",
               "forecast_missing", "top_reasons", "draft")
HISTORY_KEYS = ("run", "issued_at", "p", "level")


def _run_order(run: str) -> int:
    return config.RUNS.index(run)


def build_plan(night: dt.date, summaries: dict[str, dict[str, Any]],
               results: list[dict[str, Any]]) -> dict[str, Any]:
    """Latest run per stretch plus the earlier runs of the same night as history."""
    latest_run = max(summaries, key=_run_order) if summaries else None
    latest_summary = summaries.get(latest_run, {}) if latest_run else {}
    by_stretch: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        by_stretch.setdefault(r["stretch_id"], []).append(r)

    stretches = []
    for s in config.STRETCHES:
        runs = sorted(by_stretch.get(s.id, []), key=lambda r: _run_order(r["run"]))
        latest = runs[-1] if runs else None
        stretches.append({
            "id": s.id, "name": s.name, "name_hi": s.name_hi,
            "station": latest.get("station", s.station) if latest else s.station,
            "extrapolated": bool(latest.get("extrapolated")) if latest
            else s.station in config.EXTRAPOLATED_STATIONS,
            "latest": {k: latest.get(k) for k in LATEST_KEYS} if latest else None,
            "history": [{k: r.get(k) for k in HISTORY_KEYS} for r in runs[:-1]],
        })
    return {
        "night": night.isoformat(),
        "generated_at": latest_summary.get("generated_at"),
        "feed_status": latest_summary.get("feed_status",
                                          {"source": "none", "latest_obs_age_min": None, "stale": True}),
        "stretches": stretches,
    }
