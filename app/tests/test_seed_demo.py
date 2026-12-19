"""The demo seed turns replay plans back into stored runs that the plan route serves unchanged."""
import importlib.util
import json
from pathlib import Path

import pytest
from conftest import api_event

from handlers import api
from kohra.store import Store

APP = Path(__file__).resolve().parents[1]
REPLAYS = APP / "frontend" / "data" / "replays.json"


@pytest.mark.skipif(not REPLAYS.exists(), reason="replay data not generated yet")
def test_seeded_replay_round_trips(aws_env, monkeypatch):
    spec = importlib.util.spec_from_file_location("seed_demo", APP / "scripts" / "seed_demo.py")
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    store = Store()
    monkeypatch.setattr(api, "_store", store)
    assert seed.seed_replays(store) > 0
    replay = json.loads(REPLAYS.read_text(encoding="utf-8"))["replays"][0]
    plan = json.loads(api.handler(api_event("GET /api/plan", query={"night": replay["plan"]["night"]}))["body"])
    for got, want in zip(plan["stretches"], replay["plan"]["stretches"]):
        assert got["id"] == want["id"]
        assert got["latest"]["level"] == want["latest"]["level"]
        assert got["latest"]["p"] == pytest.approx(want["latest"]["p"])
        assert [h["run"] for h in got["history"]] == [h["run"] for h in want["history"]]
