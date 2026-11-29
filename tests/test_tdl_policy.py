import pytest
from pydantic import ValidationError

from tdl_contract import validate_tdl_event
from tdl_policy import authorize_tdl_event


def event():
    return validate_tdl_event({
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
            "audience": ["ung-nexus", "ung-atlas"],
            "classification": "internal",
            "policy_version": "ung-data-policy:1",
            "purpose": "authorized_observation_fusion",
            "correlation_id": "corr-001",
            "idempotency_key": "draco:obs-1:detected:v1",
        },
        "data": {"observation_id": "obs-1"},
    })


def grants():
    return {
        "id": "janus:service:ung-draco",
        "permissions": [
            "nexus.events.audience:ung-nexus",
            "nexus.events.audience:ung-atlas",
            "nexus.events.classification:internal",
            "nexus.events.purpose:authorized_observation_fusion",
        ],
    }


def test_explicit_janus_grants_authorize_event():
    assert authorize_tdl_event(grants(), event()) == "janus:service:ung-draco"


def test_caller_cannot_spoof_producer_identity():
    principal = grants()
    principal["id"] = "janus:service:other"
    with pytest.raises(ValueError, match="producer_id"):
        authorize_tdl_event(principal, event())


def test_missing_audience_grant_denies_event():
    principal = grants()
    principal["permissions"].remove("nexus.events.audience:ung-atlas")
    with pytest.raises(ValueError, match="audience"):
        authorize_tdl_event(principal, event())


def test_missing_classification_grant_denies_event():
    principal = grants()
    principal["permissions"].remove("nexus.events.classification:internal")
    with pytest.raises(ValueError, match="classification"):
        authorize_tdl_event(principal, event())


def test_missing_purpose_grant_denies_event():
    principal = grants()
    principal["permissions"].remove("nexus.events.purpose:authorized_observation_fusion")
    with pytest.raises(ValueError, match="purpose"):
        authorize_tdl_event(principal, event())


def test_missing_stable_janus_subject_denies_event():
    principal = grants()
    principal.pop("id")
    with pytest.raises(ValueError, match="stable JANUS"):
        authorize_tdl_event(principal, event())
