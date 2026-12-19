"""Shared fixtures: import path, fake AWS credentials and moto-backed resources."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))

os.environ.update({
    "AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_SESSION_TOKEN": "testing",
    "AWS_DEFAULT_REGION": "ap-south-1", "AWS_REGION": "ap-south-1",
})
for name in ("SETTINGS_PREFIX", "BEDROCK_ENABLED", "POLLY_ENABLED", "ONSET_TAG_ENABLED"):
    os.environ.pop(name, None)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _reset_caches(monkeypatch):
    from kohra import aws, config, model

    config.clear_cache()
    model.clear_cache()
    aws.reset()
    yield
    config.clear_cache()
    model.clear_cache()
    aws.reset()


@pytest.fixture
def aws_env(monkeypatch):
    """moto-backed table, data bucket, SNS topic and approval state machine; env vars point at them."""
    import boto3
    from moto import mock_aws

    with mock_aws():
        ddb = boto3.client("dynamodb")
        ddb.create_table(
            TableName="kohra-test", BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"}
                                  for n in ("PK", "SK", "GSI1PK", "GSI1SK")],
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            GlobalSecondaryIndexes=[{
                "IndexName": "GSI1",
                "KeySchema": [{"AttributeName": "GSI1PK", "KeyType": "HASH"},
                              {"AttributeName": "GSI1SK", "KeyType": "RANGE"}],
                "Projection": {"ProjectionType": "ALL"}}],
        )
        s3 = boto3.client("s3")
        s3.create_bucket(Bucket="kohra-data-test",
                         CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        topic = boto3.client("sns").create_topic(Name="kohra-alerts")["TopicArn"]
        sqs = boto3.client("sqs")
        queue_url = sqs.create_queue(QueueName="alerts-tap")["QueueUrl"]
        queue_arn = sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["QueueArn"])[
            "Attributes"]["QueueArn"]
        boto3.client("sns").subscribe(TopicArn=topic, Protocol="sqs", Endpoint=queue_arn,
                                      Attributes={"RawMessageDelivery": "true"})
        definition = (APP / "statemachine" / "approval.asl.json").read_text().replace(
            "${WorkflowFunctionArn}", "arn:aws:lambda:ap-south-1:123456789012:function:workflow")
        sm = boto3.client("stepfunctions").create_state_machine(
            name="approval", definition=definition,
            roleArn="arn:aws:iam::123456789012:role/sfn")["stateMachineArn"]
        monkeypatch.setenv("TABLE_NAME", "kohra-test")
        monkeypatch.setenv("DATA_BUCKET", "kohra-data-test")
        monkeypatch.setenv("ALERT_TOPIC_ARN", topic)
        monkeypatch.setenv("STATE_MACHINE_ARN", sm)
        yield {"s3": s3, "topic": topic, "queue_url": queue_url, "state_machine": sm, "sqs": sqs}


def sns_messages(env) -> list[str]:
    """Bodies published to the alert topic so far (read from the SQS tap)."""
    resp = env["sqs"].receive_message(QueueUrl=env["queue_url"], MaxNumberOfMessages=10)
    return [m["Body"] for m in resp.get("Messages", [])]


def api_event(route: str, body=None, claims=None, query=None, path=None) -> dict:
    """HTTP API (payload 2.0) event for the router."""
    event = {"routeKey": route, "headers": {"origin": "http://localhost:8000"},
             "queryStringParameters": query, "pathParameters": path,
             "body": json.dumps(body) if body is not None else None, "isBase64Encoded": False,
             "requestContext": {}}
    if claims is not None:
        event["requestContext"] = {"authorizer": {"jwt": {"claims": claims}}}
    return event


OFFICER = {"sub": "u-1", "name": "Inspector R. Singh", "cognito:groups": "[officers]"}
PATROL = {"sub": "u-2", "name": "Patrol 7", "cognito:groups": "[patrols]"}
