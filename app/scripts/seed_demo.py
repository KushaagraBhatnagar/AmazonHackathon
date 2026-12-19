"""Load the replay nights and the backtest scorecard into DynamoDB so a fresh deployment has something to show.

Replay nights keep their real dates (for example ``GET /api/plan?night=2025-12-30``) and are marked
``"source": "replay"``; nothing is written for tonight, so live data is never mixed with replays.

Usage: ``TABLE_NAME=kohra-desk-prod python3 scripts/seed_demo.py [--dry-run]``
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))

from kohra.store import Store  # noqa: E402

DATA = APP / "frontend" / "data"


def runs_from_plan(plan: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Per-run stretch items rebuilt from a Plan response (latest run plus history)."""
    runs: dict[str, list[dict[str, Any]]] = {}
    for s in plan["stretches"]:
        common = {"stretch_id": s["id"], "station": s.get("station"), "extrapolated": s.get("extrapolated"),
                  "night": plan["night"], "source": "replay"}
        latest = s.get("latest")
        if latest:
            runs.setdefault(latest["run"], []).append({**common, **latest})
        for h in s.get("history", []):
            runs.setdefault(h["run"], []).append({**common, **h})
    return runs


def seed_replays(store: Store | None) -> int:
    path = DATA / "replays.json"
    if not path.exists():
        print("no replays.json; skipping replays")
        return 0
    count = 0
    for replay in json.loads(path.read_text(encoding="utf-8"))["replays"]:
        plan = replay["plan"]
        night = dt.date.fromisoformat(plan["night"])
        for run, items in runs_from_plan(plan).items():
            summary = {"run": run, "night": plan["night"], "generated_at": plan.get("generated_at"),
                       "feed_status": plan.get("feed_status"), "source": "replay",
                       "issued_at": items[0].get("issued_at")}
            if store is not None:
                store.put_run(night, run, summary, items)
            count += len(items)
        print(f"replay {plan['night']} ({replay.get('title')}): seeded")
    return count


def seed_scorecard(store: Store | None) -> int:
    path = DATA / "scorecard.json"
    if not path.exists():
        print("no scorecard.json; skipping scorecard")
        return 0
    card = json.loads(path.read_text(encoding="utf-8"))
    if store is not None:
        for row in card["nights"]:
            store.put_scorecard_night(card["season"], {**row, "source": "backtest"})
        store.put_scorecard_totals(card["season"], card["totals"], card["updated_at"])
    print(f"scorecard {card['season']}: {len(card['nights'])} nights")
    return len(card["nights"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="read and convert only; write nothing")
    args = parser.parse_args()
    store = None if args.dry_run else Store()
    items = seed_replays(store)
    rows = seed_scorecard(store)
    print(f"done: {items} run items, {rows} scorecard rows{' (dry run)' if args.dry_run else ''}")


if __name__ == "__main__":
    main()
