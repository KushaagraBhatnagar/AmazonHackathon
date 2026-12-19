"""Task handlers for the approval state machine (statemachine/approval.asl.json).

Actions:
* ``register``: first task (``.waitForTaskToken``): store the task token on the PENDING proposal. The workflow
  then waits up to 30 minutes for ``POST /api/proposals/{id}/decision``.
* ``publish``: after approval, send the approved sign (or the patrol-check request) to the control room via SNS.
* ``expire``: no decision in time; mark the proposal EXPIRED.
"""
from __future__ import annotations

import logging
import os
from typing import Any

from kohra import aws, config
from kohra.proposals import approved_message
from kohra.store import ConflictError, Store

log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def register(event: dict[str, Any]) -> dict[str, Any]:
    store().set_task_token(event["proposal_id"], event["task_token"], event.get("execution_arn"))
    return {"registered": True}


def publish(event: dict[str, Any]) -> dict[str, Any]:
    proposal = store().get_proposal(event["proposal_id"])
    if proposal is None or proposal["status"] != "APPROVED":
        raise ConflictError(f"proposal {event['proposal_id']} is not approved")
    subject, message = approved_message(proposal)
    topic = config.env("ALERT_TOPIC_ARN")
    if topic:
        aws.client("sns").publish(TopicArn=topic, Subject=subject, Message=message)
    store().audit("SIGN_PUBLISHED", "system", proposal["stretch_id"],
                  {"proposal_id": proposal["proposal_id"], "mode": proposal["mode"],
                   "speed_car": proposal.get("speed_car"), "speed_heavy": proposal.get("speed_heavy"),
                   "sign": proposal["sign"]})
    return {"published": True}


def expire(event: dict[str, Any]) -> dict[str, Any]:
    proposal_id = event["proposal_id"]
    try:
        proposal = store().transition(proposal_id, "PENDING", "EXPIRED",
                                      {"decision_note": "no decision within 30 minutes"})
    except ConflictError:
        log.info("proposal %s was decided before expiry", proposal_id)
        return {"expired": False}
    store().audit("PROPOSAL_EXPIRED", "system", proposal["stretch_id"],
                  {"proposal_id": proposal_id, "error": (event.get("error") or {}).get("Error")})
    return {"expired": True}


ACTIONS = {"register": register, "publish": publish, "expire": expire}


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    action = ACTIONS.get(event.get("action", ""))
    if action is None:
        raise ValueError(f"unknown action {event.get('action')!r}")
    return action(event)
