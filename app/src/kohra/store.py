"""DynamoDB single-table access patterns.

| Item | PK | SK | GSI1PK / GSI1SK |
|---|---|---|---|
| Run result for one stretch | ``NIGHT#<date>`` | ``RUN#<run>#<stretch>`` | – |
| Run summary (feed status, archive key) | ``NIGHT#<date>`` | ``RUNMETA#<run>`` | – |
| Audit event | ``NIGHT#<date>`` | ``AUDIT#<utc time>#<id>`` | – |
| Proposal (with task token) | ``PROPOSAL#<id>`` | ``META`` | ``PSTATUS#<status>`` / created_at |
| Scorecard night | ``SCORECARD#<season>`` | ``NIGHT#<date>#<station>`` | – |
| Scorecard totals | ``SCORECARD`` | ``SEASON#<season>`` | – |

Every item carries ``expires_at`` (epoch seconds, DynamoDB TTL) about two winters ahead, so the table cleans
itself while keeping a full season for the scorecard and audit.
"""
from __future__ import annotations

import datetime as dt
import time
import uuid
from typing import Any

from boto3.dynamodb.conditions import Attr, Key

from . import config
from .util import iso_utc, night_for, to_dynamo, to_jsonable, utcnow

RETENTION_S = 730 * 24 * 3600
PROPOSAL_STATUSES = ("PENDING", "APPROVED", "REJECTED", "EXPIRED")
_PRIVATE = {"PK", "SK", "GSI1PK", "GSI1SK", "expires_at", "task_token", "entity"}


class ConflictError(Exception):
    """A conditional write failed (the item is not in the expected state)."""


def _clean(item: dict[str, Any] | None) -> dict[str, Any] | None:
    if item is None:
        return None
    return to_jsonable({k: v for k, v in item.items() if k not in _PRIVATE})


class Store:
    """Thin wrapper over the table; one instance per Lambda container."""

    def __init__(self, table: Any = None) -> None:
        if table is None:
            import boto3

            table = boto3.resource("dynamodb").Table(config.env("TABLE_NAME", "kohra-desk"))
        self.table = table

    # -------------------------------------------------------------- helpers

    def _put(self, item: dict[str, Any], **kwargs: Any) -> None:
        item = {**item, "expires_at": int(time.time()) + RETENTION_S}
        self.table.put_item(Item=to_dynamo(item), **kwargs)

    def _query_all(self, **kwargs: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        while True:
            resp = self.table.query(**kwargs)
            items.extend(resp.get("Items", []))
            if "LastEvaluatedKey" not in resp:
                return items
            kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    # -------------------------------------------------------------- runs

    def put_run(self, night: dt.date, run: str, summary: dict[str, Any],
                stretches: list[dict[str, Any]]) -> None:
        """Write one run: a summary item and one item per stretch."""
        pk = f"NIGHT#{night.isoformat()}"
        with self.table.batch_writer() as batch:
            expires = int(time.time()) + RETENTION_S
            batch.put_item(Item=to_dynamo({**summary, "PK": pk, "SK": f"RUNMETA#{run}", "entity": "runmeta",
                                           "expires_at": expires}))
            for s in stretches:
                batch.put_item(Item=to_dynamo({**s, "PK": pk, "SK": f"RUN#{run}#{s['stretch_id']}",
                                               "entity": "run", "expires_at": expires}))

    def night_runs(self, night: dt.date) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
        """(summaries by run, stretch results) for a night."""
        items = self._query_all(KeyConditionExpression=Key("PK").eq(f"NIGHT#{night.isoformat()}")
                                & Key("SK").begins_with("RUN"))
        summaries = {i["run"]: _clean(i) for i in items if i["SK"].startswith("RUNMETA#")}
        results = [_clean(i) for i in items if i["SK"].startswith("RUN#")]
        return summaries, results  # type: ignore[return-value]

    def run_summary(self, night: dt.date, run: str) -> dict[str, Any] | None:
        resp = self.table.get_item(Key={"PK": f"NIGHT#{night.isoformat()}", "SK": f"RUNMETA#{run}"})
        return _clean(resp.get("Item"))

    # -------------------------------------------------------------- proposals

    def put_proposal(self, proposal: dict[str, Any]) -> None:
        self._put({**proposal, "PK": f"PROPOSAL#{proposal['proposal_id']}", "SK": "META",
                   "entity": "proposal", "GSI1PK": f"PSTATUS#{proposal['status']}",
                   "GSI1SK": proposal["created_at"]},
                  ConditionExpression=Attr("PK").not_exists())

    def get_proposal(self, proposal_id: str, with_token: bool = False) -> dict[str, Any] | None:
        item = self.table.get_item(Key={"PK": f"PROPOSAL#{proposal_id}", "SK": "META"}).get("Item")
        if item is None:
            return None
        out = _clean(item) or {}
        if with_token:
            out["task_token"] = item.get("task_token")
        return out

    def list_proposals(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """Newest first; all statuses when ``status`` is None."""
        statuses = [status] if status else list(PROPOSAL_STATUSES)
        items: list[dict[str, Any]] = []
        for s in statuses:
            resp = self.table.query(IndexName="GSI1", KeyConditionExpression=Key("GSI1PK").eq(f"PSTATUS#{s}"),
                                    ScanIndexForward=False, Limit=limit)
            items.extend(resp.get("Items", []))
        items.sort(key=lambda i: i["GSI1SK"], reverse=True)
        return [_clean(i) for i in items[:limit]]  # type: ignore[misc]

    def set_task_token(self, proposal_id: str, token: str, execution_arn: str | None = None) -> None:
        """Store the Step Functions task token while the proposal is still pending."""
        try:
            self.table.update_item(
                Key={"PK": f"PROPOSAL#{proposal_id}", "SK": "META"},
                UpdateExpression="SET task_token = :t, execution_arn = :e",
                ConditionExpression=Attr("status").eq("PENDING"),
                ExpressionAttributeValues={":t": token, ":e": execution_arn},
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException as exc:
            raise ConflictError(f"proposal {proposal_id} is not pending") from exc

    def transition(self, proposal_id: str, from_status: str, to_status: str,
                   fields: dict[str, Any] | None = None) -> dict[str, Any]:
        """Move a proposal between statuses atomically and return the new item."""
        values = {**(fields or {}), "status": to_status, "GSI1PK": f"PSTATUS#{to_status}"}
        names = {f"#f{i}": k for i, k in enumerate(values)}
        expr = ", ".join(f"#f{i} = :v{i}" for i in range(len(values)))
        attr_values = {f":v{i}": v for i, v in enumerate(values.values())}
        attr_values[":from"] = from_status
        try:
            resp = self.table.update_item(
                Key={"PK": f"PROPOSAL#{proposal_id}", "SK": "META"},
                UpdateExpression=f"SET {expr} REMOVE task_token",
                ConditionExpression="#status = :from",
                ExpressionAttributeNames={**names, "#status": "status"},
                ExpressionAttributeValues=to_dynamo(attr_values),
                ReturnValues="ALL_NEW",
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException as exc:
            raise ConflictError(f"proposal {proposal_id} is not {from_status}") from exc
        return _clean(resp["Attributes"]) or {}

    # -------------------------------------------------------------- audit

    def audit(self, event_type: str, actor: str, stretch_id: str | None, detail: dict[str, Any],
              at: dt.datetime | None = None) -> dict[str, Any]:
        """Append an audit event to the night it happened in."""
        at = at or utcnow()
        event = {"time": iso_utc(at, ms=True), "type": event_type, "actor": actor, "stretch_id": stretch_id,
                 "detail": detail}
        self._put({**event, "PK": f"NIGHT#{night_for(at).isoformat()}",
                   "SK": f"AUDIT#{event['time']}#{uuid.uuid4().hex[:8]}", "entity": "audit"})
        return event

    def list_audit(self, night: dt.date) -> list[dict[str, Any]]:
        items = self._query_all(KeyConditionExpression=Key("PK").eq(f"NIGHT#{night.isoformat()}")
                                & Key("SK").begins_with("AUDIT#"))
        return [_clean(i) for i in items]  # type: ignore[misc]

    # -------------------------------------------------------------- scorecard

    def put_scorecard_night(self, season: str, row: dict[str, Any]) -> None:
        self._put({**row, "PK": f"SCORECARD#{season}", "SK": f"NIGHT#{row['night']}#{row['station']}",
                   "entity": "scorecard_night"})

    def scorecard_nights(self, season: str) -> list[dict[str, Any]]:
        items = self._query_all(KeyConditionExpression=Key("PK").eq(f"SCORECARD#{season}"))
        return [_clean(i) for i in items]  # type: ignore[misc]

    def put_scorecard_totals(self, season: str, totals: dict[str, Any], updated_at: str) -> None:
        self._put({"PK": "SCORECARD", "SK": f"SEASON#{season}", "entity": "scorecard", "season": season,
                   "totals": totals, "updated_at": updated_at})

    def scorecard_totals(self, season: str) -> dict[str, Any] | None:
        return _clean(self.table.get_item(Key={"PK": "SCORECARD", "SK": f"SEASON#{season}"}).get("Item"))
