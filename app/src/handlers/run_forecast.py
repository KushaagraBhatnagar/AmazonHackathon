"""Scheduled forecast runs: 18:00 evening plan, 22:00 night check, 00:00 midnight update (+ retry).

Event: ``{"run": "1800" | "2200" | "0000", "retry": false, "night": "YYYY-MM-DD" (optional backfill)}``.

Each run fetches the airport reports and the forecast, computes features per stretch, scores the run's model,
compares with the earlier runs of the night, stores the result, archives every input and output in S3, sends one
SNS message when any level changed and emits CloudWatch metrics. The retry run only repeats the 00:00 update
when that update had to work without a fresh midnight report.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
from typing import Any

from kohra import aws, config, metar, model, openmeteo, safety, signs
from kohra.features import compute_features
from kohra.store import Store
from kohra.util import iso_utc, issue_time, night_for, parse_night, utcnow

log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

METRIC_NAMESPACE = "KohraDesk"
_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


# ------------------------------------------------------------------ per stretch


def _features_for(run: str, night: dt.date, obs: list[dict[str, Any]], forecast: dict[str, Any] | None,
                  stretch: config.Stretch) -> tuple[str, dict[str, Any]]:
    """Features from the stretch's station, or from its fallback when that one has a fresher report."""
    feats = compute_features(run, night, obs, forecast, stretch.station)
    age = feats.get("_obs_age_min")
    if stretch.fallback and (age is None or age > config.REPORT_MISSING_MIN):
        alt = compute_features(run, night, obs, forecast, stretch.fallback)
        alt_age = alt.get("_obs_age_min")
        if alt_age is not None and (age is None or alt_age < age):
            return stretch.fallback, alt
    return stretch.station, feats


def _draft(stretch: config.Stretch, level: str) -> dict[str, Any] | None:
    """Prepared speed and sign for the worst case still handled by a number (50 m); never sent by itself."""
    if level not in ("WATCH", "LIKELY"):
        return None
    car, heavy = safety.safe_speeds(config.DRAFT_VISIBILITY_M, "dry", config.speed_caps())
    sign = signs.make_sign(stretch, "SPEED", car)
    return {"speed_car": car, "speed_heavy": heavy, "visibility_assumed_m": config.DRAFT_VISIBILITY_M,
            "sign": sign}


def score_stretch(run: str, night: dt.date, mdl: dict[str, Any], obs: list[dict[str, Any]],
                  forecast: dict[str, Any] | None, stretch: config.Stretch, earlier: list[str],
                  prev_level: str | None, now: dt.datetime) -> dict[str, Any]:
    """Score one stretch. Without a forecast the model falls back to typical values for the forecast inputs;
    the result then carries ``forecast_missing`` so the screen and the alarm make that visible."""
    station, feats = _features_for(run, night, obs, forecast, stretch)
    scored = model.score(mdl, feats)
    level = model.level_for(scored["p"], earlier, mdl.get("thresholds"))
    age = feats.get("_obs_age_min")
    return {
        "stretch_id": stretch.id, "run": run, "night": night.isoformat(),
        "issued_at": iso_utc(issue_time(run, night)), "generated_at": iso_utc(now),
        "p": round(scored["p"], 4), "level": level, "prev_level": prev_level,
        "onset_tag": model.onset_tag(run, level, bool(feats.get("_dense_before_issue")),
                                     config.flag("onset_tag_enabled")),
        "obs_missing": age is None or age > config.REPORT_MISSING_MIN,
        "obs_age_min": round(age) if age is not None else None,
        "forecast_missing": not forecast,
        "station": station, "extrapolated": station in config.EXTRAPOLATED_STATIONS,
        "top_reasons": scored["top_reasons"], "imputed": scored["imputed"],
        "model_version": scored["model_version"],
        "draft": _draft(stretch, level),
        "features": {k: v for k, v in feats.items() if not k.startswith("_")},
    }


# ------------------------------------------------------------------ run


def _history(night: dt.date, run: str) -> tuple[dict[str, list[str]], dict[str, str], dict[str, str]]:
    """Per stretch: levels of the earlier runs, the previous run's level, and the level last announced.

    The last announced level includes an earlier result of this same run, so a retry only notifies about
    changes against what the control room was already told.
    """
    _, results = store().night_runs(night)
    order = config.RUNS.index(run)
    earlier: dict[str, list[str]] = {}
    previous: dict[str, tuple[int, str]] = {}
    announced: dict[str, tuple[int, str]] = {}
    for r in results:
        sid, idx = r["stretch_id"], config.RUNS.index(r["run"])
        if idx < order:
            earlier.setdefault(sid, []).append(r["level"])
            if idx > previous.get(sid, (-1, ""))[0]:
                previous[sid] = (idx, r["level"])
        if idx <= order and idx > announced.get(sid, (-1, ""))[0]:
            announced[sid] = (idx, r["level"])
    return (earlier, {k: v for k, (_, v) in previous.items()},
            {k: v for k, (_, v) in announced.items()})


def level_changes(results: list[dict[str, Any]], announced: dict[str, str]) -> list[tuple[str, str, str]]:
    """(stretch, old, new) for every stretch whose level differs from the last announced one."""
    changes = []
    for r in results:
        old = announced.get(r["stretch_id"], "CLEAR")
        if r["level"] != old and not (old == "CLEAR" and r["level"] == "DEESCALATED"):
            changes.append((r["stretch_id"], old, r["level"]))
    return changes


def _notify(run: str, night: dt.date, changes: list[tuple[str, str, str]],
            results: list[dict[str, Any]]) -> None:
    topic = config.env("ALERT_TOPIC_ARN")
    if not changes or not topic:
        return
    by_id = {r["stretch_id"]: r for r in results}
    lines = [f"Kohra Desk {run[:2]}:{run[2:]} run for the night of {night.isoformat()}:"]
    for sid, old, new in changes:
        r = by_id[sid]
        tag = " (Agra airport, extrapolated)" if r["extrapolated"] else ""
        lines.append(f"- {config.STRETCH_BY_ID[sid].name}: {old} -> {new}, p={r['p']:.2f}{tag}")
    lines.append("Forecast levels prepare staff only; speed limits change only after officer approval.")
    names = ", ".join(f"{config.STRETCH_BY_ID[s].name} {n}" for s, _, n in changes)
    aws.client("sns").publish(TopicArn=topic, Subject=f"Kohra Desk: {names}"[:100], Message="\n".join(lines))


def _metrics(run: str, feed: dict[str, Any], results: list[dict[str, Any]]) -> None:
    dims = [{"Name": "Run", "Value": run}]
    data = [
        {"MetricName": "RunSuccess", "Dimensions": dims, "Value": 1, "Unit": "Count"},
        {"MetricName": "FeedStale", "Value": 1.0 if feed.get("stale") else 0.0, "Unit": "Count"},
        {"MetricName": "ReportMissing", "Dimensions": dims, "Unit": "Count",
         "Value": sum(1 for r in results if r["obs_missing"])},
        {"MetricName": "LikelyStretches", "Dimensions": dims, "Unit": "Count",
         "Value": sum(1 for r in results if r["level"] == "LIKELY")},
        {"MetricName": "ForecastMissing", "Unit": "Count",
         "Value": 1.0 if any(r.get("forecast_missing") for r in results) else 0.0},
    ]
    for station, age in (feed.get("stations") or {}).items():
        data.append({"MetricName": "FeedAgeMinutes", "Dimensions": [{"Name": "Station", "Value": station}],
                     "Value": float(age if age is not None else 999), "Unit": "None"})
    aws.client("cloudwatch").put_metric_data(Namespace=METRIC_NAMESPACE, MetricData=data)


def _archive(night: dt.date, run: str, now: dt.datetime, payload: dict[str, Any]) -> str | None:
    bucket = config.env("DATA_BUCKET")
    if not bucket:
        return None
    key = f"runs/{night.isoformat()}/{run}/{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    aws.client("s3").put_object(Bucket=bucket, Key=key, ContentType="application/json",
                                Body=json.dumps(payload, default=str).encode())
    return key


def execute_run(run: str, night: dt.date, now: dt.datetime, retry: bool = False) -> dict[str, Any]:
    """Run one forecast cycle end to end and return its summary."""
    s3 = aws.client("s3")
    bucket = config.env("DATA_BUCKET")
    mdl = model.load_model(run, s3, bucket)
    obs, feed = metar.fetch_observations(now)
    forecast, forecast_source = openmeteo.forecast_for_run(s3, bucket, night.isoformat(), run, [mdl])

    earlier, prev, announced = _history(night, run)
    results = [score_stretch(run, night, mdl, obs, (forecast or {}).get(s.id), s, earlier.get(s.id, []),
                             prev.get(s.id), now) for s in config.STRETCHES]

    summary = {
        "run": run, "night": night.isoformat(), "issued_at": iso_utc(issue_time(run, night)),
        "generated_at": iso_utc(now), "retry": retry, "feed_status": feed,
        "forecast_source": forecast_source, "model_version": mdl.get("version", ""),
        "midnight_report_missing": run == "0000" and any(
            r["obs_age_min"] is None or r["obs_age_min"] > config.midnight_report_max_age_min(r["station"])
            for r in results),
        "levels": {r["stretch_id"]: r["level"] for r in results},
    }
    summary["archive_key"] = _archive(night, run, now, {"summary": summary, "observations": obs,
                                                        "forecast": forecast, "results": results})
    store().put_run(night, run, summary, results)

    changes = level_changes(results, announced)
    for sid, old, new in changes:
        store().audit("LEVEL_CHANGE", "system", sid, {"run": run, "from": old, "to": new})
    store().audit("RUN_COMPLETED", "system", None,
                  {"run": run, "retry": retry, "feed": feed.get("source"), "stale": feed.get("stale"),
                   "forecast": forecast_source, "levels": summary["levels"]})
    _notify(run, night, changes, results)
    _metrics(run, feed, results)
    return summary


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    run = str(event.get("run", ""))
    if run not in config.RUNS:
        raise ValueError(f"run must be one of {config.RUNS}")
    now = utcnow()
    night = parse_night(event.get("night")) or night_for(now)
    retry = bool(event.get("retry"))
    if retry:
        previous = store().run_summary(night, run)
        if previous is not None and not previous.get("midnight_report_missing"):
            log.info("retry skipped: %s run for %s already had a fresh report", run, night)
            return {"skipped": True, "run": run, "night": night.isoformat()}
    summary = execute_run(run, night, now, retry)
    log.info("run %s for %s done: %s", run, night, summary["levels"])
    return {"skipped": False, **summary}
