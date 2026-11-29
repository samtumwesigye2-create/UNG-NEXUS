import pytest
from tdl_contract import validate_tdl_event
from tdl_policy import authorize_tdl_event
def event():
    return validate_tdl_event({"specversion":"1.0","id":"evt-2026-000001","source":"urn:ung:draco","type":"org.ung.draco.observation.detected","time":"2026-11-28T18:30:00Z","datacontenttype":"application/json","dataschema":"urn:ung:schema:draco.observation.detected:1.0.0","ung":{"schema_version":"1.2.3","producer_id":"janus:service:ung-draco","audience":["ung-atlas"],"classification":"internal","policy_version":"ung-data-policy:1","purpose":"authorized_observation_fusion","correlation_id":"corr-001","idempotency_key":"draco:obs-1:detected:v1"},"data":{"observation_id":"obs-1"}})
def principal():
    return {"id":"janus:service:ung-draco","permissions":["nexus.events.audience:ung-atlas","nexus.events.classification:internal","nexus.events.purpose:authorized_observation_fusion"]}
def test_explicit_grants_allow(): assert authorize_tdl_event(principal(),event())=="janus:service:ung-draco"
def test_spoofed_producer_denied():
    p=principal();p["id"]="janus:service:other"
    with pytest.raises(ValueError,match="producer_id"):authorize_tdl_event(p,event())
def test_missing_audience_denied():
    p=principal();p["permissions"].remove("nexus.events.audience:ung-atlas")
    with pytest.raises(ValueError,match="audience"):authorize_tdl_event(p,event())
def test_missing_classification_denied():
    p=principal();p["permissions"].remove("nexus.events.classification:internal")
    with pytest.raises(ValueError,match="classification"):authorize_tdl_event(p,event())
def test_missing_purpose_denied():
    p=principal();p["permissions"].remove("nexus.events.purpose:authorized_observation_fusion")
    with pytest.raises(ValueError,match="purpose"):authorize_tdl_event(p,event())
def test_missing_subject_denied():
    p=principal();p.pop("id")
    with pytest.raises(ValueError,match="stable JANUS"):authorize_tdl_event(p,event())
