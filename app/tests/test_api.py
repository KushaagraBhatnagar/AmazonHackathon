"""HTTP routes: validation, auth, proposals, decisions with the edit rule, audit and plan."""
import json

import pytest
from conftest import OFFICER, PATROL, api_event
from fakes import FakeStepFunctions

from handlers import api
from kohra.proposals import ProposalService, apply_edits
from kohra.proposals import ValidationError
from kohra.store import Store

REPORT = {"stretch_id": "MT", "visibility_m": 50, "road": "dry", "queue_ahead": False, "source": "patrol",
          "reporter": "Patrol 7"}


@pytest.fixture
def app(aws_env, monkeypatch):
    sfn = FakeStepFunctions()
    store = Store()
    service = ProposalService(store, sfn, s3=aws_env["s3"])
    monkeypatch.setattr(api, "_store", store)
    monkeypatch.setattr(api, "_service", service)
    return {"sfn": sfn, "store": store, "service": service, **aws_env}


def call(route, **kwargs):
    resp = api.handler(api_event(route, **kwargs))
    return resp["statusCode"], json.loads(resp["body"]), resp["headers"]


def submit(app, body=None, claims=PATROL):
    status, body, _ = call("POST /api/reports", body=body or REPORT, claims=claims)
    assert status == 201, body
    pid = body["proposal"]["proposal_id"]
    app["store"].set_task_token(pid, "token-" + pid)   # what the workflow's first task does
    return body["proposal"]


def test_public_routes(app):
    status, body, headers = call("GET /api/health")
    assert status == 200 and body["ok"] is True and body["version"]
    assert headers["Access-Control-Allow-Origin"]
    status, body, _ = call("GET /api/stretches")
    assert [s["id"] for s in body["stretches"]] == ["GN", "JW", "NJ", "MT", "AG"]
    assert body["stretches"][3]["fallback"] == "VIDP" and body["stretches"][3]["km_from"] == 110
    assert call("GET /api/nothing")[0] == 404


def test_plan_without_runs(app):
    status, body, _ = call("GET /api/plan", query={"night": "2026-12-19"})
    assert status == 200 and body["night"] == "2026-12-19"
    assert body["feed_status"]["stale"] is True
    assert all(s["latest"] is None for s in body["stretches"])
    assert body["stretches"][3]["extrapolated"] is True
    assert call("GET /api/plan", query={"night": "19-12-2026"})[0] == 400


def test_write_routes_require_claims(app):
    assert call("POST /api/reports", body=REPORT)[0] == 401
    assert call("POST /api/proposals/{id}/decision", body={"action": "approve"}, path={"id": "x"})[0] == 401
    status, body, _ = call("POST /api/proposals/{id}/decision", body={"action": "approve"}, path={"id": "x"},
                           claims=PATROL)
    assert status == 403                       # patrols cannot approve
    assert call("POST /api/reports", body=REPORT, claims={"sub": "u", "cognito:groups": "[]"})[0] == 403


@pytest.mark.parametrize("bad", [
    {**REPORT, "stretch_id": "XX"}, {**REPORT, "visibility_m": -1}, {**REPORT, "visibility_m": "50"},
    {**REPORT, "road": "icy"}, {**REPORT, "queue_ahead": "yes"}, {**REPORT, "source": "drone"},
    {**REPORT, "note": "x" * 300}, ["not", "an", "object"],
])
def test_report_validation(app, bad):
    status, body, _ = call("POST /api/reports", body=bad, claims=PATROL)
    assert status == 400 and body["error"]


def test_report_creates_pending_proposal_and_starts_workflow(app):
    status, body, _ = call("POST /api/reports", body=REPORT, claims=PATROL)
    p = body["proposal"]
    assert status == 201 and p["status"] == "PENDING" and p["mode"] == "SPEED"
    assert (p["speed_car"], p["speed_heavy"]) == (40, 35)
    assert p["sign"]["action_en"] == "40 KM/H" and p["audio_url"] is None
    assert p["step_down"][0]["stretch_id"] == "NJ"
    assert app["sfn"].started[0]["name"] == p["proposal_id"]
    assert json.loads(app["sfn"].started[0]["input"]) == {"proposal_id": p["proposal_id"]}
    status, listed, _ = call("GET /api/proposals", query={"status": "PENDING"})
    assert [x["proposal_id"] for x in listed["proposals"]] == [p["proposal_id"]]
    assert "task_token" not in listed["proposals"][0]


def test_queue_and_stop_have_null_speeds(app):
    q = submit(app, {**REPORT, "visibility_m": 300, "queue_ahead": True})
    assert q["mode"] == "QUEUE_WARNING" and q["speed_car"] is None and q["speed_heavy"] is None
    s = submit(app, {**REPORT, "visibility_m": 20})
    assert s["mode"] == "STOP_CONVOY" and s["speed_car"] is None


def test_decision_before_token_is_conflict(app):
    _, body, _ = call("POST /api/reports", body=REPORT, claims=PATROL)
    pid = body["proposal"]["proposal_id"]
    status, err, _ = call("POST /api/proposals/{id}/decision", body={"action": "approve"}, path={"id": pid},
                          claims=OFFICER)
    assert status == 409 and "starting" in err["error"]


def test_approve(app):
    p = submit(app)
    status, body, _ = call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                           body={"action": "approve", "officer": "Inspector R. Singh"})
    assert status == 200
    d = body["proposal"]
    assert d["status"] == "APPROVED" and d["decided_by"] == "Inspector R. Singh" and d["decided_at"]
    assert app["sfn"].successes[0]["taskToken"] == "token-" + p["proposal_id"]
    # deciding twice is refused
    again = call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                 body={"action": "reject"})
    assert again[0] == 409
    # listing without a status returns all recent proposals, newest first
    p2 = submit(app, {**REPORT, "stretch_id": "GN"})
    _, listed, _ = call("GET /api/proposals")
    assert [x["proposal_id"] for x in listed["proposals"]] == [p2["proposal_id"], p["proposal_id"]]


def test_edit_approve_lowers_speed(app):
    p = submit(app)
    status, body, _ = call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                           body={"action": "edit_approve", "edits": {"speed_car": 35, "speed_heavy": 30}})
    assert status == 200
    d = body["proposal"]
    assert (d["speed_car"], d["speed_heavy"]) == (35, 30)
    assert d["sign"]["action_en"] == "35 KM/H" and d["sign"]["action_hi"] == "35 किमी/घं"
    assert d["sign"]["generated_by"] == "officer" and d["proposed_speed_car"] == 40


@pytest.mark.parametrize("edits", [
    {"speed_car": 45},                                  # raise above the proposal
    {"speed_heavy": 40},
    {"speed_car": 33},                                  # not a multiple of 5
    {"speed_car": 35, "sign": {"action_en": "40 KM/H"}},  # sign disagrees with the speed
    {"sign": {"hazard_en": "FOG 100 M"}},               # number in hazard
    {"mode": "SPEED"},                                  # field that cannot be edited
])
def test_edit_rule_rejections(app, edits):
    p = submit(app)
    status, body, _ = call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                           body={"action": "edit_approve", "edits": edits})
    assert status == 400, body
    assert app["store"].get_proposal(p["proposal_id"])["status"] == "PENDING"


def test_no_number_can_be_added_to_stop_convoy():
    proposal = {"stretch_id": "MT", "mode": "STOP_CONVOY", "speed_car": None, "speed_heavy": None,
                "sign": {"hazard_en": "DENSE FOG", "location_en": "MATHURA KM 110-140", "action_en": "STOP/CONVOY",
                         "hazard_hi": "घना कोहरा", "location_hi": "मथुरा किमी 110-140",
                         "action_hi": "रुकें/काफिले में चलें"}}
    with pytest.raises(ValidationError):
        apply_edits(proposal, {"speed_car": 20})
    with pytest.raises(ValidationError):
        apply_edits(proposal, {"sign": {"action_en": "20 KM/H"}})
    assert apply_edits(proposal, {"sign": {"action_en": "STOP - CONVOY ONLY"}})["sign"]["generated_by"] == "officer"


def test_reject(app):
    p = submit(app)
    status, body, _ = call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                           body={"action": "reject", "note": "patrol reports clearing"})
    assert status == 200 and body["proposal"]["status"] == "REJECTED"
    assert app["sfn"].failures[0]["error"] == "Rejected"


def test_decision_after_expiry(app):
    p = submit(app)
    app["sfn"].expired = True
    status, body, _ = call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                           body={"action": "approve"})
    assert status == 409 and app["store"].get_proposal(p["proposal_id"])["status"] == "EXPIRED"


def test_unknown_proposal_and_bad_action(app):
    assert call("POST /api/proposals/{id}/decision", path={"id": "nope"}, claims=OFFICER,
                body={"action": "approve"})[0] == 404
    p = submit(app)
    assert call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                body={"action": "maybe"})[0] == 400
    assert call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                body={"action": "approve", "edits": {"speed_car": 30}})[0] == 400


def test_audit_trail(app):
    p = submit(app)
    call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
         body={"action": "approve"})
    from kohra.util import night_for, utcnow
    status, body, _ = call("GET /api/audit", query={"night": night_for(utcnow()).isoformat()})
    types = [e["type"] for e in body["events"]]
    assert types == ["REPORT_RECEIVED", "PROPOSAL_CREATED", "PROPOSAL_APPROVED"]
    assert body["events"][0]["actor"] == "Patrol 7" and body["events"][2]["actor"] == "Inspector R. Singh"


def test_scorecard_empty(app):
    status, body, _ = call("GET /api/scorecard")
    assert status == 200 and body["nights"] == [] and body["season"]


def test_sensor_check_proposal(app):
    p = submit(app, {**REPORT, "visibility_m": 0, "source": "camera"})
    assert p["mode"] == "SENSOR_CHECK" and p["sensor_fault"] is True and p["step_down"] == []
    status, _, _ = call("POST /api/proposals/{id}/decision", path={"id": p["proposal_id"]}, claims=OFFICER,
                        body={"action": "edit_approve", "edits": {"sign": {"action_en": "SLOW"}}})
    assert status == 400
