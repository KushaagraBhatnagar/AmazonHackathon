"""Lazily created AWS clients, shared within one Lambda container."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

_RETRY = Config(retries={"max_attempts": 3, "mode": "standard"}, connect_timeout=5, read_timeout=20)


@lru_cache(maxsize=None)
def client(name: str) -> Any:
    """boto3 client for a service (``s3``, ``sns``, ``stepfunctions``, ``cloudwatch``, ``polly`` ...)."""
    if name == "s3":
        # Regional virtual-hosted endpoint so presigned audio URLs work right after bucket creation.
        return boto3.client("s3", config=_RETRY.merge(Config(signature_version="s3v4",
                                                             s3={"addressing_style": "virtual"})))
    return boto3.client(name, config=_RETRY)


def reset() -> None:
    """Drop cached clients (used by tests that swap AWS mocks)."""
    client.cache_clear()
