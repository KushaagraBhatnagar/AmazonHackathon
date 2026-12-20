"""Offline tests: feature building, scoring, safe speed, and the API against mocked AWS (moto).

Run:  pip install pytest moto boto3 && python -m pytest app/tests -q
"""
import json
import os
import sys
from datetime import date, datetime, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from kohra import features, model, safety  # noqa: E402
from kohra.plan import build_plan  # noqa: E402
from kohra.stretches import STRETCHES  # noqa: E402

IST = features.IST
NIGHT = date(2026, 12, 21)
NOW = datetime(2026, 12, 20, 18, 5, tzinfo=IST)


def fake_forecast(rh):
    times, T, Td, RH, CC = [], [], [], [], []
    start = datetime(2026, 12, 20, 0, 0)
    for h in range(72):
        t = start + timedelta(hours=h)
        times.append(t.strftime("%Y-%m-%dT%H:%M"))
        T.append(9.0); Td.append(8.0 if rh > 90 else 2.0); RH.append(rh); CC.append(5.0)
    return {"hourly": {"time": times, "temperature_2m": T, "dew_point_2m": Td,
                       "relative_humidity_2m": RH, "cloud_cover": CC}}


def fake_metar_csv(foggy):
    """IEM onlycomma CSV in UTC. Evening 18:00 IST = 12:30 UTC."""
    lines = ["station,valid,tmpf,dwpf,sknt,vsby,wxcodes"]
    start = datetime(2026, 12, 19, 0, 0)
    for k in range(0, 2 * 24 * 2):
        t = start + timedelta(minutes=30 * k)
        vis = "0.12" if foggy and t.hour < 4 else "2.50"
        lines.append(f"VIDP,{t:%Y-%m-%d %H:%M},50.0,{48.2 if foggy else 39.2},2,{vis},BR")
        lines.append(f"VIAG,{t:%Y-%m-%d %H:%M},51.8,{48.2 if foggy else 39.2},3,{vis},HZ")
    return "\n".join(lines)


def test_forecast_features_night_means():
    f = features.forecast_features(fake_forecast(96.0), NIGHT)
    assert f["prev_bm_RH"] == 96.0 and f["prev_bm_T"] == 9.0


def test_obs_features_use_only_evening_and_last_night():
    obs = features.parse_metars(fake_metar_csv(True))["VIDP"]
    f, info = features.obs_features(obs, NIGHT, NOW)
    assert round(f["o18_dpd"], 2) == 1.0          # 50F - 48.2F = 1 C
    assert info["last_night_min_vis_m"] == 193      # 0.12 mi
    assert info["obs_time"].startswith("20 Dec 18:00")


def test_foggy_night_scores_higher_than_dry_night():
    wet = build_plan(NOW, [fake_forecast(97.0)] * 5, features.parse_metars(fake_metar_csv(True)))
    dry = build_plan(NOW, [fake_forecast(55.0)] * 5, features.parse_metars(fake_metar_csv(False)))
    assert wet["night"] == "2026-12-21"
    assert all(s["level"] == "LIKELY" for s in wet["stretches"])
    assert all(s["level"] == "CLEAR" for s in dry["stretches"])
    assert wet["stretches"][0]["reasons"][0]["effect"] == "raises risk"


def test_missing_data_imputes_and_still_scores():
    plan = build_plan(NOW, [None] * 5, {})
    assert len(plan["stretches"]) == len(STRETCHES)
    assert len(plan["stretches"][0]["missing_inputs"]) == 9


def test_safe_speed_matches_ssd():
    s = safety.safe_speed(50, "dry")
    assert s["light_kmh"] == 40 and safety.ssd(40) <= 50
    assert safety.safe_speed(500)["light_kmh"] == 100 and safety.safe_speed(500)["heavy_kmh"] == 80
    assert safety.safe_speed(10)["convoy"] is True
    assert safety.safe_speed(50, "wet")["light_kmh"] <= s["light_kmh"]


# ------------------------------------------------------------------ API with mocked AWS

@pytest.fixture
def aws(monkeypatch):
    moto = pytest.importorskip("moto")
    import boto3
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "x"); monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    with moto.mock_aws():
        ddb = boto3.resource("dynamodb")
        ddb.create_table(TableName="t", BillingMode="PAY_PER_REQUEST",
                         KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"},
                                    {"AttributeName": "sk", "KeyType": "RANGE"}],
                         AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                                               {"AttributeName": "sk", "AttributeType": "S"}])
        topic = boto3.client("sns").create_topic(Name="k")["TopicArn"]
        import handlers
        monkeypatch.setattr(handlers, "TABLE", "t"); monkeypatch.setattr(handlers, "TOPIC", topic)
        monkeypatch.setattr(handlers, "STATE_MACHINE", "")
        monkeypatch.setattr(handlers, "_ddb", None); monkeypatch.setattr(handlers, "_sns", None)
        monkeypatch.setattr(handlers, "build_plan",
                            lambda: build_plan(NOW, [fake_forecast(97.0)] * 5,
                                               features.parse_metars(fake_metar_csv(True))))
        monkeypatch.setattr(handlers.llm, "brief", lambda p: {"text": handlers.llm.template_brief(p), "source": "t"})
        yield handlers


def call(h, method, path, body=None):
    r = h.api({"requestContext": {"http": {"method": method}}, "rawPath": path,
               "body": json.dumps(body) if body else None}, None)
    return r["statusCode"], json.loads(r["body"])


def test_api_plan_report_approve(aws):
    code, plan = call(aws, "POST", "/plan/run")
    assert code == 200 and plan["stretches"][0]["level"] == "LIKELY"
    code, latest = call(aws, "GET", "/plan")
    assert latest["night"] == plan["night"]
    code, rep = call(aws, "POST", "/reports", {"stretch_id": "S3", "visibility_m": 60, "surface": "dry"})
    assert code == 201 and rep["status"] == "PENDING_APPROVAL" and rep["draft_light_kmh"] == 40
    code, done = call(aws, "POST", "/reports/approve", {"sk": rep["sk"], "officer": "SI Verma", "light_kmh": 30})
    assert code == 200 and done["light_kmh"] == 30 and "30" in done["sign"]["hi"]
    code, again = call(aws, "POST", "/reports/approve", {"sk": rep["sk"]})
    assert code == 409
    code, reports = call(aws, "GET", "/reports")
    assert reports[0]["status"] == "APPROVED" and "task_token" not in reports[0]
    assert call(aws, "POST", "/reports", {"stretch_id": "S9", "visibility_m": 60})[0] == 400
