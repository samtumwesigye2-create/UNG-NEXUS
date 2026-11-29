"""Strict canonical UNG-TDL event contract at the NEXUS boundary.

Transport-specific NexusEnvelope/LAGRANGE/PULSAR records remain unchanged.
This validator is an explicit boundary adapter and does not authenticate producer claims.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SUPPORTED_SCHEMA_MAJOR = 1
CLASSIFICATIONS = {"public", "internal", "confidential", "restricted", "top_secret"}
_SECRET_FIELD_NAMES = {
    "authorization", "access_token", "refresh_token", "password",
    "private_key", "secret", "session_cookie", "client_secret",
}


def _reject_secret_fields(value: Any, path: str = "event") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).strip().lower()
            if normalized in _SECRET_FIELD_NAMES or normalized.endswith("_access_token"):
                raise ValueError(f"credential-bearing field is not permitted at {path}.{key}")
            _reject_secret_fields(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_fields(child, f"{path}[{index}]")


def _version_major(value: str) -> int:
    match = re.fullmatch(r"(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)", value)
    if not match:
        raise ValueError("schema_version must use semantic version MAJOR.MINOR.PATCH")
    return int(match.group(1))


class Integrity(BaseModel):
    model_config = ConfigDict(extra="allow")
    algorithm: str = Field(min_length=3, max_length=40)
    key_id: str = Field(min_length=1, max_length=160)
    value: str = Field(min_length=1, max_length=4096)


class UNGGovernance(BaseModel):
    model_config = ConfigDict(extra="allow")
    schema_version: str = Field(min_length=5, max_length=32)
    producer_id: str = Field(min_length=3, max_length=200)
    audience: list[str] = Field(min_length=1, max_length=50)
    classification: str
    policy_version: str = Field(min_length=1, max_length=100)
    purpose: str = Field(min_length=3, max_length=160)
    correlation_id: str = Field(min_length=1, max_length=160)
    idempotency_key: str = Field(min_length=1, max_length=200)
    integrity: Integrity | None = None

    @field_validator("schema_version")
    @classmethod
    def valid_semver(cls, value: str) -> str:
        if _version_major(value) != SUPPORTED_SCHEMA_MAJOR:
            raise ValueError("unsupported schema major version")
        return value

    @field_validator("classification")
    @classmethod
    def valid_classification(cls, value: str) -> str:
        if value not in CLASSIFICATIONS:
            raise ValueError("unsupported classification")
        return value

    @field_validator("audience")
    @classmethod
    def valid_audience(cls, value: list[str]) -> list[str]:
        if any(not item.strip() for item in value) or len(set(value)) != len(value):
            raise ValueError("audience entries must be non-empty and unique")
        return value


class TdlEvent(BaseModel):
    """CloudEvents-compatible UNG event; extra optional extension fields are preserved."""
    model_config = ConfigDict(extra="allow")
    specversion: str = "1.0"
    id: str = Field(min_length=8, max_length=200)
    source: str = Field(min_length=3, max_length=200)
    type: str = Field(min_length=3, max_length=200)
    time: datetime
    datacontenttype: str = "application/json"
    dataschema: str = Field(min_length=3, max_length=300)
    ung: UNGGovernance
    data: dict[str, Any]

    @field_validator("specversion")
    @classmethod
    def supported_cloud_event_version(cls, value: str) -> str:
        if value != "1.0":
            raise ValueError("unsupported CloudEvents specversion")
        return value

    @field_validator("time")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("event time must include a timezone")
        return value

    @field_validator("datacontenttype")
    @classmethod
    def json_only(cls, value: str) -> str:
        if value != "application/json":
            raise ValueError("only application/json is supported by this contract")
        return value

    @model_validator(mode="before")
    @classmethod
    def no_credentials(cls, value: Any) -> Any:
        _reject_secret_fields(value)
        return value


def validate_tdl_event(value: dict[str, Any]) -> TdlEvent:
    """Validate syntax and governance shape; caller must separately verify JANUS identity/policy."""
    return TdlEvent.model_validate(value)
