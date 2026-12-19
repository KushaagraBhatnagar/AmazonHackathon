"""Step Functions task handlers and the state machine definition."""
import json
from pathlib import Path

import pytest
from conftest import sns_messages
from fakes import FakeStepFunctions

from handlers import workflow
from kohra.proposals import ProposalService
from kohra.store import ConflictError, Store

ASL = json.loads((Path(__file__).resolve().parents[1] / "statemachine" / "approval.asl.json").read_text())
REPORT = {"stretch_id": "MT", "visibility_m": 75.0, "road": "dry", "queue_ahead": False, "source": "patrol",
          "reporter": "Patrol 7", "note": None}


@pytest.fixture
def svc(aws_env, monkeypatch):
    store = Store()
    monkeypatch.setattr(workflow, "_store", store)
    return ProposalService(store, FakeStepFunctions())


def test_state_machine_shape():
    wait = ASL["States"][ASL["StartAt"]]
    assert wait["Resource"].endswith(".waitForTaskToken") and wait["TimeoutSeconds"] == 1800
    assert wait["Parameters"]["Payload"]["task_token.$"] == "$$.Task.Token"
    catches = {tuple(c["ErrorEquals"]): c["Next"] for c in wait["Catch"]}
    assert catches[("Rejected",)] == "Rejected" and catches[("States.ALL",)] == "Expire"
    assert ASL["States"]["Expired"] == {"Type": "Fail", "Error": "EXPIRED",
                                       "Cause": "No officer decision within 30 minutes"}


def test_register_approve_publish(svc, aws_env):
    p = svc.create(REPORT, "Patrol 7")
    workflow.handler({"action": "register", "proposal_id": p["proposal_id"], "task_token": "tok"})
    svc.decide(p["proposal_id"], {"action": "approve", "officer": None, "note": None, "edits": {}}, "Insp. Rao")
    assert workflow.handler({"action": "publish", "proposal_id": p["proposal_id"]}) == {"published": True}
    msgs = sns_messages(aws_env)
    assert len(msgs) == 1
    assert "MATHURA KM 110-140" in msgs[0] and "55 KM/H" in msgs[0] and "Upstream Naujheel" in msgs[0]
    assert "Approved by Insp. Rao" in msgs[0]


def test_publish_refuses_unapproved(svc):
    p = svc.create(REPORT, "Patrol 7")
    with pytest.raises(ConflictError):
        workflow.handler({"action": "publish", "proposal_id": p["proposal_id"]})


def test_expire(svc):
    p = svc.create(REPORT, "Patrol 7")
    out = workflow.handler({"action": "expire", "proposal_id": p["proposal_id"],
                            "error": {"Error": "States.Timeout"}})
    assert out == {"expired": True}
    assert svc.store.get_proposal(p["proposal_id"])["status"] == "EXPIRED"
    # an already decided proposal is left alone
    assert workflow.handler({"action": "expire", "proposal_id": p["proposal_id"]}) == {"expired": False}


def test_register_after_decision_fails(svc):
    p = svc.create(REPORT, "Patrol 7")
    workflow.handler({"action": "expire", "proposal_id": p["proposal_id"]})
    with pytest.raises(ConflictError):
        workflow.handler({"action": "register", "proposal_id": p["proposal_id"], "task_token": "t"})


def test_unknown_action():
    with pytest.raises(ValueError):
        workflow.handler({"action": "dance"})


def test_state_machine_accepted_by_step_functions(aws_env):
    import boto3
    sm = boto3.client("stepfunctions").describe_state_machine(stateMachineArn=aws_env["state_machine"])
    assert json.loads(sm["definition"])["StartAt"] == "WaitForOfficer"
