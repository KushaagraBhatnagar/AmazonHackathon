"""Live response: patrol or camera report -> rule-based proposal -> officer decision (CONTRACT section 7).

Creating a proposal stores it as PENDING and starts the Step Functions approval workflow; the workflow's first
task stores its task token on the proposal and waits up to 30 minutes. A decision resolves that token.
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from . import audio, config, safety, signs
from .store import ConflictError, Store
from .util import iso_utc, utcnow

log = logging.getLogger(__name__)

ROADS = ("dry", "wet")
SOURCES = ("patrol", "camera")
ACTIONS = ("approve", "edit_approve", "reject")


class ValidationError(ValueError):
    """The request body is invalid (HTTP 400)."""


class NotFoundError(LookupError):
    """No such proposal (HTTP 404)."""


# ------------------------------------------------------------------ validation


def _text(value: Any, field: str, max_len: int, required: bool = False) -> str | None:
    if value is None or value == "":
        if required:
            raise ValidationError(f"{field} is required")
        return None
    if not isinstance(value, str) or len(value) > max_len:
        raise ValidationError(f"{field} must be text of at most {max_len} characters")
    return value.strip()


def validate_report(body: Any) -> dict[str, Any]:
    """Check a Report body and return it with defaults filled in."""
    if not isinstance(body, dict):
        raise ValidationError("body must be a JSON object")
    stretch_id = body.get("stretch_id")
    if stretch_id not in config.STRETCH_BY_ID:
        raise ValidationError(f"stretch_id must be one of {sorted(config.STRETCH_BY_ID)}")
    vis = body.get("visibility_m")
    if isinstance(vis, bool) or not isinstance(vis, (int, float)) or not 0 <= vis <= 10000:
        raise ValidationError("visibility_m must be a number from 0 to 10000")
    road = body.get("road", "dry")
    if road not in ROADS:
        raise ValidationError("road must be dry or wet")
    queue = body.get("queue_ahead", False)
    if not isinstance(queue, bool):
        raise ValidationError("queue_ahead must be true or false")
    source = body.get("source", "patrol")
    if source not in SOURCES:
        raise ValidationError("source must be patrol or camera")
    return {"stretch_id": stretch_id, "visibility_m": float(vis), "road": road, "queue_ahead": queue,
            "source": source, "reporter": _text(body.get("reporter"), "reporter", 60),
            "note": _text(body.get("note"), "note", 280)}


def validate_decision(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ValidationError("body must be a JSON object")
    action = body.get("action")
    if action not in ACTIONS:
        raise ValidationError(f"action must be one of {list(ACTIONS)}")
    edits = body.get("edits") or {}
    if not isinstance(edits, dict):
        raise ValidationError("edits must be an object")
    if action != "edit_approve" and edits:
        raise ValidationError("edits are only allowed with edit_approve")
    return {"action": action, "officer": _text(body.get("officer"), "officer", 80),
            "note": _text(body.get("note"), "note", 280), "edits": edits}


def apply_edits(proposal: dict[str, Any], edits: dict[str, Any]) -> dict[str, Any]:
    """Return the speed and sign fields after an officer's edits.

    An edit may lower a speed but never raise it above the proposal, and it cannot add a number to a mode that
    has none (stop/convoy, stopped traffic, sensor check). The edited sign is checked like a generated one.
    """
    unknown = set(edits) - {"speed_car", "speed_heavy", "sign"}
    if unknown:
        raise ValidationError(f"cannot edit {sorted(unknown)}")
    if proposal["mode"] == "SENSOR_CHECK":
        raise ValidationError("a sensor check cannot be edited; a patrol must confirm the reading")
    out = {"speed_car": proposal.get("speed_car"), "speed_heavy": proposal.get("speed_heavy")}
    for key in ("speed_car", "speed_heavy"):
        if key not in edits:
            continue
        value = edits[key]
        if proposal.get(key) is None:
            raise ValidationError(f"{key} cannot be set in mode {proposal['mode']}")
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0 or value % 5:
            raise ValidationError(f"{key} must be a positive multiple of 5")
        if value > proposal[key]:
            raise ValidationError(f"{key} cannot be raised above the proposed {proposal[key]} km/h")
        out[key] = value

    sign = dict(proposal["sign"])
    sign_edits = edits.get("sign") or {}
    if not isinstance(sign_edits, dict) or set(sign_edits) - set(signs.KEYS):
        raise ValidationError(f"sign edits may only change {list(signs.KEYS)}")
    sign.update(sign_edits)
    if out["speed_car"] != proposal.get("speed_car") and "action_en" not in sign_edits:
        template = signs.template_sign(config.STRETCH_BY_ID[proposal["stretch_id"]], "SPEED", out["speed_car"])
        sign.update(action_en=template["action_en"], action_hi=template["action_hi"])
    if sign_edits or out["speed_car"] != proposal.get("speed_car"):
        sign["generated_by"] = "officer"
    _check_sign(proposal, sign, out["speed_car"])
    out["sign"] = sign
    return out


def _check_sign(proposal: dict[str, Any], sign: dict[str, Any], speed_car: int | None) -> None:
    stretch = config.STRETCH_BY_ID[proposal["stretch_id"]]
    if speed_car is not None:
        problems = signs.validate(sign, stretch, speed_car)
    else:  # no number allowed except the km marks
        problems = [p for p in signs.validate(sign, stretch, -1) if "exactly the speed" not in p]
        problems += [f"{k} has a number" for k in ("action_en", "action_hi")
                     if any(ch.isdigit() for ch in str(sign.get(k, "")))]
    if problems:
        raise ValidationError("sign rejected: " + "; ".join(problems))


# ------------------------------------------------------------------ service


class ProposalService:
    """Create proposals and apply decisions; AWS clients are injected for testing."""

    def __init__(self, store: Store, sfn: Any, s3: Any = None, polly: Any = None, bedrock: Any = None,
                 state_machine_arn: str | None = None, data_bucket: str | None = None) -> None:
        self.store = store
        self.sfn = sfn
        self.s3 = s3
        self.polly = polly
        self.bedrock = bedrock
        self.state_machine_arn = state_machine_arn or config.env("STATE_MACHINE_ARN")
        self.data_bucket = data_bucket or config.env("DATA_BUCKET")

    def public(self, proposal: dict[str, Any]) -> dict[str, Any]:
        """API view: internal fields removed, audio key turned into a fresh presigned URL."""
        out = {k: v for k, v in proposal.items() if k not in ("audio_key", "execution_arn", "task_token")}
        key = proposal.get("audio_key")
        out["audio_url"] = (audio.presigned_url(self.s3, self.data_bucket, key)
                            if key and self.s3 is not None and self.data_bucket else None)
        return out

    def create(self, report: dict[str, Any], actor: str) -> dict[str, Any]:
        """Build a PENDING proposal from a validated report and start the approval workflow."""
        stretch = config.STRETCH_BY_ID[report["stretch_id"]]
        rules = safety.propose(stretch.id, report["visibility_m"], report["road"], report["queue_ahead"],
                               report["source"])
        proposal_id = str(uuid.uuid4())
        proposal = {
            "proposal_id": proposal_id, "created_at": iso_utc(utcnow(), ms=True),
            **{k: report[k] for k in ("stretch_id", "visibility_m", "road", "queue_ahead", "source", "note")},
            "reporter": report["reporter"] or actor, "submitted_by": actor,
            **rules,
            "sign": signs.make_sign(stretch, rules["mode"], rules["speed_car"], self.bedrock),
            "audio_key": None, "status": "PENDING",
            "decided_by": None, "decided_at": None, "decision_note": None,
        }
        if rules["mode"] != "SENSOR_CHECK" and self.polly is not None and self.s3 is not None and self.data_bucket:
            proposal["audio_key"] = audio.synthesize(self.polly, self.s3, self.data_bucket, proposal_id,
                                                     proposal["sign"])
        self.store.put_proposal(proposal)
        self.store.audit("REPORT_RECEIVED", actor, stretch.id,
                         {"proposal_id": proposal_id, "visibility_m": report["visibility_m"],
                          "road": report["road"], "queue_ahead": report["queue_ahead"],
                          "source": report["source"], "reporter": proposal["reporter"]})
        self.store.audit("PROPOSAL_CREATED", "system", stretch.id,
                         {"proposal_id": proposal_id, "mode": rules["mode"], "speed_car": rules["speed_car"],
                          "speed_heavy": rules["speed_heavy"], "sign_by": proposal["sign"]["generated_by"]})
        self.sfn.start_execution(stateMachineArn=self.state_machine_arn, name=proposal_id,
                                 input=json.dumps({"proposal_id": proposal_id}))
        return self.public(proposal)

    def decide(self, proposal_id: str, decision: dict[str, Any], actor: str) -> dict[str, Any]:
        """Apply an officer's decision and resolve the workflow's task token."""
        current = self.store.get_proposal(proposal_id, with_token=True)
        if current is None:
            raise NotFoundError(proposal_id)
        if current["status"] != "PENDING":
            raise ConflictError(f"proposal is already {current['status']}")
        token = current.get("task_token")
        if not token:
            raise ConflictError("the approval workflow is still starting; try again in a few seconds")

        action = decision["action"]
        fields: dict[str, Any] = {"decided_by": actor, "decided_at": iso_utc(utcnow()),
                                  "decision_note": decision["note"], "decision_action": action,
                                  "officer_label": decision["officer"]}
        if action == "edit_approve":
            edited = apply_edits(current, decision["edits"])
            fields.update(edited, proposed_speed_car=current.get("speed_car"),
                          proposed_speed_heavy=current.get("speed_heavy"))
        new_status = "REJECTED" if action == "reject" else "APPROVED"
        updated = self.store.transition(proposal_id, "PENDING", new_status, fields)

        try:
            if new_status == "APPROVED":
                self.sfn.send_task_success(taskToken=token, output=json.dumps(
                    {"proposal_id": proposal_id, "status": new_status}))
            else:
                self.sfn.send_task_failure(taskToken=token, error="Rejected",
                                           cause=(decision["note"] or "Rejected by officer")[:200])
        except (self.sfn.exceptions.TaskTimedOut, self.sfn.exceptions.InvalidToken) as exc:
            self.store.transition(proposal_id, new_status, "EXPIRED", {"decision_note": "decided after expiry"})
            raise ConflictError("the proposal expired before the decision arrived") from exc

        event = {"APPROVED": "PROPOSAL_APPROVED", "REJECTED": "PROPOSAL_REJECTED"}[new_status]
        self.store.audit(event, actor, current["stretch_id"],
                         {"proposal_id": proposal_id, "action": action, "note": decision["note"],
                          "officer": decision["officer"], "speed_car": updated.get("speed_car"),
                          "speed_heavy": updated.get("speed_heavy")})
        return self.public(updated)


def approved_message(proposal: dict[str, Any]) -> tuple[str, str]:
    """SNS subject and body for an approved proposal."""
    stretch = config.STRETCH_BY_ID[proposal["stretch_id"]]
    sign = proposal["sign"]
    if proposal["mode"] == "SENSOR_CHECK":
        subject = f"Kohra Desk: patrol check requested - {stretch.name}"
        lines = [f"Camera reported 0 m visibility on {stretch.name} (km {stretch.km_from}-{stretch.km_to}).",
                 "Treated as a possible sensor fault. Send a patrol to confirm before any change."]
    else:
        subject = f"Kohra Desk: approved sign - {stretch.name}"
        lines = [f"{sign['hazard_en']} | {sign['location_en']} | {sign['action_en']}",
                 f"{sign['hazard_hi']} | {sign['location_hi']} | {sign['action_hi']}"]
        if proposal.get("speed_car") is not None:
            lines.append(f"Cars {proposal['speed_car']} km/h, heavy vehicles {proposal['speed_heavy']} km/h.")
        for step in proposal.get("step_down", []):
            near = config.STRETCH_BY_ID[step["stretch_id"]]
            lines.append(f"Upstream {near.name}: {step['text_en']} (cars {step['speed_car']}, "
                         f"heavy {step['speed_heavy']} km/h)")
    lines.append(f"Approved by {proposal.get('decided_by')} at {proposal.get('decided_at')} "
                 f"(proposal {proposal['proposal_id']}).")
    return subject[:100], "\n".join(lines)
