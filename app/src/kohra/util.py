"""Time helpers (IST/UTC) and HTTP JSON helpers shared by the handlers."""
from __future__ import annotations

import datetime as dt
import json
import urllib.request
from decimal import Decimal
from typing import Any

IST_OFFSET = dt.timedelta(hours=5, minutes=30)
IST = dt.timezone(IST_OFFSET, "IST")
UTC = dt.timezone.utc
USER_AGENT = "KohraDesk/1.0 (fog planning service)"


def utcnow() -> dt.datetime:
    """Current time, timezone aware, in UTC."""
    return dt.datetime.now(UTC)


def iso_utc(t: dt.datetime, ms: bool = False) -> str:
    """Format a datetime as ``YYYY-MM-DDTHH:MM:SSZ`` (or with milliseconds, for ordering events)."""
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    t = t.astimezone(UTC)
    if ms:
        return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(s: str) -> dt.datetime:
    """Parse an ISO-8601 time; naive values are taken as UTC."""
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


def night_for(t: dt.datetime) -> dt.date:
    """The night a moment belongs to: from 12:00 IST on D-1 up to 12:00 IST on D is night D."""
    local = t.astimezone(IST)
    return local.date() + dt.timedelta(days=1) if local.hour >= 12 else local.date()


def season_for(night: dt.date) -> str:
    """Fog season label, e.g. ``2026-27`` for any night from July 2026 to June 2027."""
    start = night.year if night.month >= 7 else night.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def issue_time(run: str, night: dt.date) -> dt.datetime:
    """Aware UTC issue time of a run for night D (18:00 and 22:00 are on D-1 IST)."""
    base = dt.datetime(night.year, night.month, night.day, tzinfo=IST)
    hours = {"1800": -6, "2200": -2, "0000": 0}[run]
    return (base + dt.timedelta(hours=hours)).astimezone(UTC)


def parse_night(value: str | None) -> dt.date | None:
    """Parse ``YYYY-MM-DD``; returns None when the value is missing or malformed."""
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def to_jsonable(obj: Any) -> Any:
    """Convert DynamoDB ``Decimal`` values (recursively) into int/float for JSON output."""
    if isinstance(obj, Decimal):
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    return obj


def to_dynamo(obj: Any) -> Any:
    """Convert floats (recursively) into ``Decimal`` so boto3 can store them in DynamoDB."""
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, float):
        return Decimal(str(round(obj, 6)))
    if isinstance(obj, dict):
        return {k: to_dynamo(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_dynamo(v) for v in obj]
    return obj


def http_get(url: str, timeout: float = 15.0) -> bytes:
    """GET a URL and return the body; raises on HTTP or network errors."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https URLs only
        return resp.read()


def dumps(obj: Any) -> str:
    """Compact JSON with Decimal support and readable non-ASCII (Hindi) text."""
    return json.dumps(to_jsonable(obj), ensure_ascii=False, separators=(",", ":"))
