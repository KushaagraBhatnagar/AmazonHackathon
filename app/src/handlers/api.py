"""HTTP API router (API Gateway HTTP API, payload format 2.0) for every route in CONTRACT section 7.

Read routes are public; ``POST /api/reports`` needs a signed-in officer or patrol and
``POST /api/proposals/{id}/decision`` needs an officer. API Gateway's JWT authorizer verifies the token; this
handler re-checks that claims are present and reads the actor's name and groups from them.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any, Callable

from kohra import aws, config
from kohra.plan import build_plan
from kohra.proposals import (NotFoundError, ProposalService, ValidationError, validate_decision,
                             validate_report)
from kohra.store import PROPOSAL_STATUSES, ConflictError, Store
from kohra.util import dumps, night_for, parse_night, season_for, utcnow

log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

Response = dict[str, Any]
_store: Store | None = None
_service: ProposalService | None = None


class Forbidden(Exception):
    """Signed in but not in a group allowed to use the route (HTTP 403)."""


class Unauthorized(Exception):
    """No verified identity on a protected route (HTTP 401)."""


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def service() -> ProposalService:
    global _service
    if _service is None:
        _service = ProposalService(
            store(), aws.client("stepfunctions"), s3=aws.client("s3"), polly=aws.client("polly"),
            bedrock=aws.client("bedrock-runtime"))
    return _service


# ------------------------------------------------------------------ request helpers


def _origin_headers(event: dict[str, Any]) -> dict[str, str]:
    allowed = [o.strip() for o in (config.env("ALLOWED_ORIGINS", "*") or "*").split(",")]
    origin = (event.get("headers") or {}).get("origin", "")
    value = "*" if "*" in allowed else (origin if origin in allowed else allowed[0])
    return {"Access-Control-Allow-Origin": value, "Vary": "Origin"}


def respond(event: dict[str, Any], status: int, body: Any) -> Response:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store",
                    **_origin_headers(event)},
        "body": dumps(body),
    }


def _body(event: dict[str, Any]) -> Any:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if len(raw) > 10_000:
        raise ValidationError("body too large")
    try:
        return json.loads(raw) if raw else None
    except json.JSONDecodeError as exc:
        raise ValidationError("body is not valid JSON") from exc


def claims(event: dict[str, Any]) -> dict[str, Any]:
    return (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}


def groups(c: dict[str, Any]) -> set[str]:
    """``cognito:groups`` arrives as a list, or as a string such as ``[officers patrols]``."""
    raw = c.get("cognito:groups") or []
    if isinstance(raw, str):
        raw = raw.strip("[]").replace(",", " ").split()
    return {g.strip() for g in raw if g.strip()}


def require(event: dict[str, Any], allowed: set[str]) -> str:
    """Actor name for a protected route; raises when the caller is anonymous or not in an allowed group."""
    c = claims(event)
    if not c.get("sub"):
        raise Unauthorized()
    if not groups(c) & allowed:
        raise Forbidden()
    return str(c.get("name") or c.get("email") or c.get("cognito:username") or c["sub"])


def _query(event: dict[str, Any]) -> dict[str, str]:
    return event.get("queryStringParameters") or {}


def _night(event: dict[str, Any]):
    value = _query(event).get("night")
    night = parse_night(value)
    if value and night is None:
        raise ValidationError("night must be YYYY-MM-DD")
    return night or night_for(utcnow())


# ------------------------------------------------------------------ routes


def health(event: dict[str, Any]) -> Response:
    return respond(event, 200, {"ok": True, "version": config.VERSION})


def stretches(event: dict[str, Any]) -> Response:
    return respond(event, 200, {"stretches": [s.to_dict() for s in config.STRETCHES]})


def plan(event: dict[str, Any]) -> Response:
    night = _night(event)
    summaries, results = store().night_runs(night)
    return respond(event, 200, build_plan(night, summaries, results))


def list_proposals(event: dict[str, Any]) -> Response:
    status = _query(event).get("status")
    if status and status not in PROPOSAL_STATUSES:
        raise ValidationError(f"status must be one of {list(PROPOSAL_STATUSES)}")
    items = store().list_proposals(status)
    return respond(event, 200, {"proposals": [service().public(p) for p in items]})


def create_report(event: dict[str, Any]) -> Response:
    actor = require(event, {"officers", "patrols"})
    report = validate_report(_body(event))
    return respond(event, 201, {"proposal": service().create(report, actor)})


def decide(event: dict[str, Any]) -> Response:
    actor = require(event, {"officers"})
    proposal_id = (event.get("pathParameters") or {}).get("id", "")
    if not proposal_id or len(proposal_id) > 64:
        raise ValidationError("proposal id is missing")
    decision = validate_decision(_body(event))
    return respond(event, 200, {"proposal": service().decide(proposal_id, decision, actor)})


def audit(event: dict[str, Any]) -> Response:
    events = sorted(store().list_audit(_night(event)), key=lambda e: e["time"])
    return respond(event, 200, {"events": events})


def scorecard(event: dict[str, Any]) -> Response:
    season = _query(event).get("season") or season_for(night_for(utcnow()))
    totals = store().scorecard_totals(season) or {}
    nights = sorted(store().scorecard_nights(season), key=lambda r: (r["night"], r["station"]), reverse=True)
    return respond(event, 200, {"season": season, "updated_at": totals.get("updated_at"),
                                "totals": totals.get("totals", {}), "nights": nights})


ROUTES: dict[str, Callable[[dict[str, Any]], Response]] = {
    "GET /api/health": health,
    "GET /api/stretches": stretches,
    "GET /api/plan": plan,
    "GET /api/proposals": list_proposals,
    "POST /api/reports": create_report,
    "POST /api/proposals/{id}/decision": decide,
    "GET /api/audit": audit,
    "GET /api/scorecard": scorecard,
}


def handler(event: dict[str, Any], context: Any = None) -> Response:
    route = ROUTES.get(event.get("routeKey", ""))
    if route is None:
        return respond(event, 404, {"error": "not found"})
    try:
        return route(event)
    except ValidationError as exc:
        return respond(event, 400, {"error": str(exc)})
    except Unauthorized:
        return respond(event, 401, {"error": "sign in required"})
    except Forbidden:
        return respond(event, 403, {"error": "your account is not allowed to do this"})
    except NotFoundError:
        return respond(event, 404, {"error": "proposal not found"})
    except ConflictError as exc:
        return respond(event, 409, {"error": str(exc)})
    except Exception:
        log.exception("unhandled error on %s", event.get("routeKey"))
        return respond(event, 500, {"error": "internal error"})
