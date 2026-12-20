"""Lambda entry points for Kohra Desk.

evening_plan  - EventBridge Scheduler, 18:00 IST daily: score every stretch, store, brief, notify.
api           - API Gateway (HTTP API) routes for the dashboard.
save_token    - Step Functions waitForTaskToken step: parks the approval token on the report.
"""
import json
import os
import uuid
from datetime import datetime

import boto3
from boto3.dynamodb.conditions import Key

from kohra import features, llm, safety
from kohra.plan import build_plan
from kohra.stretches import BY_ID

TABLE = os.environ.get("TABLE_NAME", "")
TOPIC = os.environ.get("TOPIC_ARN", "")
STATE_MACHINE = os.environ.get("STATE_MACHINE_ARN", "")

_ddb = None
_sns = None
_sfn = None


def table():
    global _ddb
    _ddb = _ddb or boto3.resource("dynamodb").Table(TABLE)
    return _ddb


def sns():
    global _sns
    _sns = _sns or boto3.client("sns")
    return _sns


def sfn():
    global _sfn
    _sfn = _sfn or boto3.client("stepfunctions")
    return _sfn


# ---------------------------------------------------------------- evening plan

def run_plan():
    plan = build_plan()
    plan["brief"] = llm.brief(plan)
    table().put_item(Item={"pk": "PLAN", "sk": f"{plan['night']}#{plan['issued_at']}",
                           "body": json.dumps(plan, ensure_ascii=False)})
    flagged = [s for s in plan["stretches"] if s["level"] != "CLEAR"]
    if TOPIC and flagged:
        sns().publish(TopicArn=TOPIC, Subject=f"Kohra Desk: fog plan for night of {plan['night']}"[:100],
                      Message=plan["brief"]["text"])
    return plan


def evening_plan(event, context):
    plan = run_plan()
    return {"night": plan["night"], "levels": {s["id"]: s["level"] for s in plan["stretches"]}}


# ---------------------------------------------------------------- approvals (Step Functions)

def save_token(event, context):
    """Called by Step Functions with the task token; stores it so an officer can approve from the dashboard."""
    table().update_item(
        Key={"pk": "REPORT", "sk": event["sk"]},
        UpdateExpression="SET task_token = :t",
        ExpressionAttributeValues={":t": event["token"]},
    )
    return {"ok": True}


# ---------------------------------------------------------------- HTTP API

def _resp(status, body):
    return {"statusCode": status, "headers": {"Content-Type": "application/json",
                                               "Access-Control-Allow-Origin": "*"},
            "body": json.dumps(body, ensure_ascii=False, default=str)}


def _latest(pk, limit=1):
    r = table().query(KeyConditionExpression=Key("pk").eq(pk),
                      ScanIndexForward=False, Limit=limit)
    return r.get("Items", [])


def _public_report(item):
    item = dict(item)
    item.pop("task_token", None)
    item.pop("pk", None)
    return item


def create_report(body):
    stretch = BY_ID.get(body.get("stretch_id"))
    vis = float(body.get("visibility_m", 0))
    surface = body.get("surface", "dry")
    if not stretch or not (0 < vis <= 10000) or surface not in safety.FRICTION:
        return _resp(400, {"error": "need stretch_id (S1-S5), visibility_m (1-10000) and surface dry|wet"})
    speed = safety.safe_speed(vis, surface)
    now = datetime.now(features.IST)
    rid = uuid.uuid4().hex[:8]
    item = {
        "pk": "REPORT", "sk": f"{now.isoformat(timespec='seconds')}#{rid}", "id": rid,
        "stretch_id": stretch["id"], "stretch_name": stretch["name"],
        "visibility_m": str(int(vis)), "surface": surface, "source": body.get("source", "patrol"),
        "draft_light_kmh": speed["light_kmh"], "draft_heavy_kmh": speed["heavy_kmh"],
        "convoy": speed["convoy"], "sign": safety.sign_text(vis, speed),
        "status": "PENDING_APPROVAL", "reported_at": now.isoformat(timespec="minutes"),
    }
    table().put_item(Item=item)
    if STATE_MACHINE:
        sfn().start_execution(stateMachineArn=STATE_MACHINE, name=f"report-{rid}",
                              input=json.dumps({"sk": item["sk"], "id": rid}))
    return _resp(201, _public_report(item))


def decide(body, approved):
    sk = body.get("sk")
    items = table().get_item(Key={"pk": "REPORT", "sk": sk}).get("Item") if sk else None
    if not items:
        return _resp(404, {"error": "report not found"})
    if items["status"] != "PENDING_APPROVAL":
        return _resp(409, {"error": f"report already {items['status']}"})
    token = items.get("task_token")
    if STATE_MACHINE and not token:
        return _resp(409, {"error": "approval workflow is still starting, try again in a second"})
    officer = (body.get("officer") or "duty officer")[:40]
    light = int(body.get("light_kmh", items["draft_light_kmh"]))
    heavy = min(int(body.get("heavy_kmh", items["draft_heavy_kmh"])), light)
    vis = float(items["visibility_m"])
    speed = {"light_kmh": light, "heavy_kmh": heavy, "convoy": light < safety.MIN_ADVISED}
    sign = safety.sign_text(vis, speed) if approved else items["sign"]
    message = (f"[{items['stretch_name']}] Visibility {int(vis)} m. Approved by {officer}.\n"
               f"EN: {sign['en']}\nHI: {sign['hi']}")
    status = "APPROVED" if approved else "REJECTED"
    table().update_item(
        Key={"pk": "REPORT", "sk": sk},
        UpdateExpression="SET #s = :s, officer = :o, final_light_kmh = :l, final_heavy_kmh = :h, sign = :g",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": status, ":o": officer, ":l": light, ":h": heavy, ":g": sign},
    )
    if token:
        sfn().send_task_success(taskToken=token, output=json.dumps(
            {"approved": approved, "message": message}, ensure_ascii=False))
    elif approved and TOPIC:  # Step Functions not wired (local run): publish directly
        sns().publish(TopicArn=TOPIC, Subject="Kohra Desk: sign update", Message=message)
    return _resp(200, {"status": status, "sign": sign, "light_kmh": light, "heavy_kmh": heavy})


def api(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _resp(400, {"error": "invalid JSON"})

    if method == "OPTIONS":
        return _resp(204, {})
    if path == "/plan" and method == "GET":
        items = _latest("PLAN")
        return _resp(200, json.loads(items[0]["body"]) if items else {"stretches": [], "night": None})
    if path == "/plan/run" and method == "POST":
        return _resp(200, run_plan())
    if path == "/reports" and method == "GET":
        return _resp(200, [_public_report(i) for i in _latest("REPORT", 20)])
    if path == "/reports" and method == "POST":
        return create_report(body)
    if path == "/reports/approve" and method == "POST":
        return decide(body, True)
    if path == "/reports/reject" and method == "POST":
        return decide(body, False)
    if path == "/speed" and method == "GET":
        q = event.get("queryStringParameters") or {}
        vis = float(q.get("visibility_m", 200))
        return _resp(200, safety.safe_speed(vis, q.get("surface", "dry")))
    return _resp(404, {"error": f"no route {method} {path}"})
