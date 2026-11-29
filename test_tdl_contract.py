import pytest
from pydantic import ValidationError

from tdl_contract import validate_tdl_event


def valid_event():
    return {
        "specversion": "1.0",
        "id": "evt-2026-000001",
        "source": "urn:ung:draco",
        "type": "org.ung.draco.observation.detected",
        "time": "2026-11-28T18:30:00Z",
        "datacontenttype": "application/json",
        "dataschema": "urn:ung:schema:draco.observation.detected:1.0.0",
        "ung": {
            "schema_version": "1.2.3",
            "producer_id": "janus:service:ung-draco",
            "audience": ["ung-nexus"],
            "classification": "internal",
            "policy_version": "ung-data-policy:1",
            "purpose": "authorized_observation_fusion",
            "correlation_id": "corr-001",
            "idempotency_key": "draco:obs-1:detected:v1",
        },
        "data": {"observation_id": "obs-1", "value": 12},
    }


def test_valid_event_and_additive_optional_fields_are_preserved():
    event = valid_event()
    event["ung"]["producer_instance"] = "atlas:node:draco-01"
    event["data"]["new_optional_field"] = {"quality": "estimated"}
    parsed = validate_tdl_event(event)
    assert parsed.ung.schema_version == "1.2.3"
    assert parsed.data["new_optional_field"]["quality"] == "estimated"


@pytest.mark.parametrize("version", ["2.0.0", "1.0", "01.0.0", "1.0.0-beta"])
def test_unsupported_or_malformed_schema_versions_are_rejected(version):
    event = valid_event()
    event["ung"]["schema_version"] = version
    with pytest.raises(ValidationError):
        validate_tdl_event(event)


def test_missing_governance_metadata_is_rejected():
    event = valid_event()
    del event["ung"]["purpose"]
    with pytest.raises(ValidationError):
        validate_tdl_event(event)


def test_classification_downgrade_or_unknown_label_is_rejected():
    event = valid_event()
    event["ung"]["classification"] = "unclassified-ish"
    with pytest.raises(ValidationError):
        validate_tdl_event(event)


def test_empty_or_duplicate_audience_is_rejected():
    event = valid_event()
    event["ung"]["audience"] = ["ung-atlas", "ung-atlas"]
    with pytest.raises(ValidationError):
        validate_tdl_event(event)


def test_timezone_free_event_time_is_rejected():
    event = valid_event()
    event["time"] = "2026-11-28T18:30:00"
    with pytest.raises(ValidationError):
        validate_tdl_event(event)


def test_credential_fields_are_rejected_recursively():
    event = valid_event()
    event["data"]["nested"] = {"access_token": "do-not-serialize"}
    with pytest.raises(ValidationError, match="credential-bearing"):
        validate_tdl_event(event)


def test_event_id_and_idempotency_key_are_separate():
    event = valid_event()
    event["ung"]["idempotency_key"] = "logical-operation-1"
    parsed = validate_tdl_event(event)
    assert parsed.id != parsed.ung.idempotency_key
