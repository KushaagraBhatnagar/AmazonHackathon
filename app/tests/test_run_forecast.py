"""Scheduled forecast runs end to end with mocked feeds and moto-backed AWS."""
import datetime as dt
import json

import boto3
import pytest
from conftest import api_event, sns_messages
from synthetic import UTC, Web, awc_payload

from handlers import api, run_forecast
from kohra import metar, openmeteo
from kohra.store import Store

NIGHT = "2026-12-20"
T1800 = dt.datetime(2026, 12, 19, 12, 42, tzinfo=UTC)   # 18:12 IST on D-1
T2200 = dt.datetime(2026, 12, 19, 16, 42, tzinfo=UTC)
T0000 = dt.datetime(2026, 12, 19, 18, 42, tzinfo=UTC)
FEED_START = dt.datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


@pytest.fixture
def env(aws_env, monkeypatch):
    store = Store()
    monkeypatch.setattr(run_forecast, "_store", store)
    monkeypatch.setattr(api, "_store", store)

    def install(now, web):
        monkeypatch.setattr(run_forecast, "utcnow", lambda: now)
        monkeypatch.setattr(metar, "http_get", web)
        monkeypatch.setattr(openmeteo, "http_get", web)
        return web
    return {"store": store, "install": install, **aws_env}


def run(env, run_id, now, foggy=True, skip=frozenset(), retry=False):
    web = env["install"](now, Web(awc_payload(FEED_START, now, foggy=foggy, skip=skip)))
    out = run_forecast.handler({"run": run_id, "retry": retry, "night": NIGHT})
    return out, web


def test_evening_run_happy_path(env):
    out, web = run(env, "1800", T1800)
    assert out["skipped"] is False and out["run"] == "1800" and out["issued_at"] == "2026-12-19T12:30:00Z"
    assert out["feed_status"]["source"] == "awc" and out["feed_status"]["stale"] is False
    assert out["forecast_source"] == "live"
    assert sum("open-meteo" in u for u in web.calls) == 1
    levels = out["levels"]
    assert set(levels) == {"GN", "JW", "NJ", "MT", "AG"}
    assert all(v in ("WATCH", "LIKELY") for v in levels.values())   # humid, calm, foggy last night

    summaries, results = env["store"].night_runs(dt.date(2026, 12, 20))
    assert set(summaries) == {"1800"} and len(results) == 5
    mt = next(r for r in results if r["stretch_id"] == "MT")
    assert mt["station"] == "VIAG" and mt["extrapolated"] is True and mt["obs_missing"] is False
    assert mt["draft"]["speed_car"] == 40 and mt["draft"]["speed_heavy"] == 35
    assert mt["draft"]["sign"]["action_en"] == "40 KM/H"
    assert len(mt["top_reasons"]) == 3 and mt["prev_level"] is None

    archive = env["s3"].get_object(Bucket="kohra-data-test", Key=summaries["1800"]["archive_key"])
    payload = json.loads(archive["Body"].read())
    assert {"summary", "observations", "forecast", "results"} <= set(payload)
    assert all(o["time"] <= "2026-12-19T12:42:00Z" for o in payload["observations"])

    msgs = sns_messages(env)
    assert len(msgs) == 1 and "18:00 run" in msgs[0] and "Mathura" in msgs[0]
    metrics = boto3.client("cloudwatch").list_metrics(Namespace="KohraDesk")["Metrics"]
    assert {m["MetricName"] for m in metrics} >= {"RunSuccess", "FeedStale", "FeedAgeMinutes", "ReportMissing"}

    # the public plan shows the run
    resp = api.handler(api_event("GET /api/plan", query={"night": NIGHT}))
    plan = json.loads(resp["body"])
    mt_plan = next(s for s in plan["stretches"] if s["id"] == "MT")
    assert mt_plan["latest"]["run"] == "1800" and mt_plan["extrapolated"] is True
    assert plan["feed_status"]["source"] == "awc" and mt_plan["history"] == []


def test_unchanged_levels_send_no_second_alert(env):
    run(env, "1800", T1800)
    sns_messages(env)
    out, _ = run(env, "2200", T2200)
    _, results = env["store"].night_runs(dt.date(2026, 12, 20))
    r22 = [r for r in results if r["run"] == "2200"]
    assert all(r["prev_level"] in ("WATCH", "LIKELY") for r in r22)
    changed = [r for r in r22 if r["level"] != r["prev_level"]]
    msgs = sns_messages(env)
    assert len(msgs) == (1 if changed else 0)
    assert out["forecast_source"] == "cache"   # night runs reuse the evening forecast


def test_deescalation_and_alert(env, monkeypatch):
    run(env, "1800", T1800)
    sns_messages(env)
    real_score = run_forecast.model.score
    monkeypatch.setattr(run_forecast.model, "score", lambda m, f: {**real_score(m, f), "p": 0.05})
    out, _ = run(env, "2200", T2200, foggy=False)
    assert set(out["levels"].values()) == {"DEESCALATED"}
    msgs = sns_messages(env)
    assert len(msgs) == 1 and "-> DEESCALATED" in msgs[0]
    plan = json.loads(api.handler(api_event("GET /api/plan", query={"night": NIGHT}))["body"])
    gn = plan["stretches"][0]
    assert gn["latest"]["level"] == "DEESCALATED" and gn["history"][0]["run"] == "1800"


def test_midnight_retry_only_when_report_missing(env):
    # Fresh midnight report: the 00:15 retry does nothing.
    run(env, "0000", T0000)
    out, _ = run(env, "0000", T0000 + dt.timedelta(minutes=15), retry=True)
    assert out["skipped"] is True


def test_midnight_retry_runs_after_missing_report(env):
    skip = {"VIDP@2026-12-19T18:30:00Z", "VIAG@2026-12-19T18:30:00Z", "VIDP@2026-12-19T18:00:00Z",
            "VIAG@2026-12-19T18:00:00Z"}
    out, _ = run(env, "0000", T0000, skip=skip)
    assert out["midnight_report_missing"] is True
    retry, _ = run(env, "0000", T0000 + dt.timedelta(minutes=15), retry=True)
    assert retry["skipped"] is False and retry["retry"] is True and retry["midnight_report_missing"] is False


def test_fallback_station_when_primary_silent(env):
    # VIAG sends nothing: Mathura and Agra fall back to Delhi and lose the extrapolation badge.
    web = env["install"](T1800, Web(awc_payload(FEED_START, T1800, stations=("VIDP",))))
    run_forecast.handler({"run": "1800", "night": NIGHT})
    _, results = env["store"].night_runs(dt.date(2026, 12, 20))
    mt = next(r for r in results if r["stretch_id"] == "MT")
    assert mt["station"] == "VIDP" and mt["extrapolated"] is False
    assert any("mesonet" in u for u in web.calls)   # VIAG stale -> IEM fallback was tried


def test_bad_run_rejected(env):
    with pytest.raises(ValueError):
        run_forecast.handler({"run": "1200"})


def test_level_changes_logic():
    results = [{"stretch_id": "GN", "level": "WATCH"}, {"stretch_id": "JW", "level": "CLEAR"},
               {"stretch_id": "NJ", "level": "DEESCALATED"}, {"stretch_id": "MT", "level": "LIKELY"}]
    announced = {"NJ": "WATCH", "MT": "LIKELY"}
    assert run_forecast.level_changes(results, announced) == [("GN", "CLEAR", "WATCH"),
                                                              ("NJ", "WATCH", "DEESCALATED")]


def test_missing_forecast_is_flagged_not_hidden(env):
    """Open-Meteo down and no cached forecast: the run still scores, but every stretch says so."""
    web = env["install"](T1800, Web(awc_payload(FEED_START, T1800, foggy=True)))
    real_call = web.__call__

    def no_forecast(url):
        if "open-meteo" in url:
            raise OSError("HTTP Error 429: Too Many Requests")
        return real_call(url)
    for mod in (metar, openmeteo):
        setattr(mod, "http_get", no_forecast)
    out = run_forecast.handler({"run": "1800", "night": NIGHT})
    assert out["forecast_source"] == "none"
    _, results = env["store"].night_runs(dt.date(2026, 12, 20))
    assert results and all(r["forecast_missing"] is True for r in results)
    plan = json.loads(api.handler(api_event("GET /api/plan", query={"night": NIGHT}))["body"])
    assert all(s["latest"]["forecast_missing"] is True for s in plan["stretches"])
    metrics = boto3.client("cloudwatch").list_metrics(Namespace="KohraDesk")["Metrics"]
    assert "ForecastMissing" in {m["MetricName"] for m in metrics}
