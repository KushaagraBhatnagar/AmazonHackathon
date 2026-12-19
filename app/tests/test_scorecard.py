"""10:00 scorecard: truth from airport reports, outcomes per run and season totals."""
import datetime as dt
import json

import pytest
from conftest import api_event
from synthetic import UTC, Web, awc_payload

from handlers import api, scorecard
from kohra import metar
from kohra.store import Store

NIGHT = dt.date(2026, 12, 20)


def result(stretch, run, level, station):
    return {"stretch_id": stretch, "run": run, "level": level, "station": station}


def test_truth_window_and_threshold():
    obs = [
        {"station": "VIDP", "time": "2026-12-19T18:29:00Z", "vis_m": 50.0},    # 23:59 IST: before the window
        {"station": "VIDP", "time": "2026-12-19T22:00:00Z", "vis_m": 201.2},   # 03:30 IST
        {"station": "VIDP", "time": "2026-12-20T04:31:00Z", "vis_m": 20.0},    # 10:01 IST: after
        {"station": "VIAG", "time": "2026-12-19T20:00:00Z", "vis_m": None},
    ]
    assert scorecard.observed_min_vis(obs, "VIDP", NIGHT) == 201.2
    assert scorecard.observed_min_vis(obs, "VIAG", NIGHT) is None
    assert scorecard.observed_min_vis(obs, "VIDP", NIGHT, start_hour=4) is None   # 00:00 run window is 01-10


@pytest.mark.parametrize("level, dense, outcome", [
    ("LIKELY", True, "HIT"), ("WATCH", True, "HIT"), ("CLEAR", True, "MISS"), ("DEESCALATED", True, "MISS"),
    ("WATCH", False, "FALSE_ALARM"), ("CLEAR", False, "CORRECT_NEGATIVE"), (None, True, None),
])
def test_outcome(level, dense, outcome):
    assert scorecard.outcome(level, dense) == outcome


def test_station_level_is_highest_of_its_stretches():
    results = [result("GN", "0000", "WATCH", "VIDP"), result("JW", "0000", "LIKELY", "VIDP"),
               result("NJ", "0000", "CLEAR", "VIDP"), result("MT", "0000", "CLEAR", "VIAG")]
    assert scorecard.station_levels(results, "VIDP") == {"0000": "LIKELY"}
    assert scorecard.station_levels(results, "VIAG") == {"0000": "CLEAR"}


def test_totals():
    rows = [{"outcome_0000": "HIT"}, {"outcome_0000": "HIT"}, {"outcome_0000": "MISS"},
            {"outcome_0000": "FALSE_ALARM"}, {"outcome_0000": "CORRECT_NEGATIVE"}]
    t = scorecard.totals(rows)["0000"]
    assert (t["hits"], t["misses"], t["false_alarms"], t["correct_negatives"]) == (2, 1, 1, 1)
    assert t["pod"] == pytest.approx(0.667, abs=1e-3) and t["far"] == pytest.approx(0.333, abs=1e-3)
    assert t["csi"] == 0.5
    assert scorecard.totals([])["1800"]["csi"] is None


def test_handler_end_to_end(aws_env, monkeypatch):
    store = Store()
    monkeypatch.setattr(scorecard, "_store", store)
    monkeypatch.setattr(api, "_store", store)
    store.put_run(NIGHT, "1800", {"run": "1800"}, [result(s, "1800", "WATCH", st) for s, st in
                                                   (("GN", "VIDP"), ("MT", "VIAG"))])
    store.put_run(NIGHT, "0000", {"run": "0000"}, [result("GN", "0000", "LIKELY", "VIDP"),
                                                   result("MT", "0000", "DEESCALATED", "VIAG")])
    now = dt.datetime(2026, 12, 20, 4, 42, tzinfo=UTC)
    monkeypatch.setattr(scorecard, "utcnow", lambda: now)
    monkeypatch.setattr(metar, "http_get", Web(awc_payload(dt.datetime(2026, 12, 19, 0, 0, tzinfo=UTC), now)))

    out = scorecard.handler({})
    rows = {r["station"]: r for r in out["rows"]}
    assert rows["VIDP"]["dense"] is True and rows["VIDP"]["observed_min_vis_m"] == 145  # 150 m -> 0.09 SM -> 145 m
    assert rows["VIDP"]["outcome_1800"] == "HIT" and rows["VIDP"]["outcome_0000"] == "HIT"
    assert rows["VIAG"]["outcome_0000"] == "MISS" and rows["VIAG"]["outcome_2200"] is None
    assert out["totals"]["0000"]["hits"] == 1 and out["totals"]["0000"]["misses"] == 1

    body = json.loads(api.handler(api_event("GET /api/scorecard", query={"season": "2026-27"}))["body"])
    assert body["season"] == "2026-27" and body["updated_at"] and len(body["nights"]) == 2
    assert body["totals"]["0000"]["csi"] == 0.5
    assert aws_env["s3"].get_object(Bucket="kohra-data-test", Key="scorecard/2026-27/2026-12-20.json")


@pytest.mark.parametrize("ist, ended", [
    ((2026, 12, 20, 10, 12), dt.date(2026, 12, 20)),   # scheduled 10:12 run scores the night that just ended
    ((2026, 12, 20, 1, 30), dt.date(2026, 12, 19)),    # middle of the night: tonight is not over yet
    ((2026, 12, 19, 22, 0), dt.date(2026, 12, 19)),    # evening: last night is the latest finished one
])
def test_last_ended_night(ist, ended):
    from kohra.util import IST
    assert scorecard.last_ended_night(dt.datetime(*ist, tzinfo=IST)) == ended


def test_scorecard_refuses_a_night_in_progress(monkeypatch):
    from kohra.util import IST
    monkeypatch.setattr(scorecard, "utcnow", lambda: dt.datetime(2026, 12, 20, 1, 30, tzinfo=IST))
    out = scorecard.handler({"night": "2026-12-20"})
    assert out["skipped"] is True and out["reason"] == "night not over"
