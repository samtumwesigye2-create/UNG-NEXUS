import pytest
from pydantic import ValidationError
from tdl_contract import validate_tdl_event
def valid_event():
    return {"specversion":"1.0","id":"evt-2026-000001","source":"urn:ung:draco","type":"org.ung.draco.observation.detected","time":"2026-11-28T18:30:00Z","datacontenttype":"application/json","dataschema":"urn:ung:schema:draco.observation.detected:1.0.0","ung":{"schema_version":"1.2.3","producer_id":"janus:service:ung-draco","audience":["ung-atlas"],"classification":"internal","policy_version":"ung-data-policy:1","purpose":"authorized_observation_fusion","correlation_id":"corr-001","idempotency_key":"draco:obs-1:detected:v1"},"data":{"observation_id":"obs-1","value":12}}
def test_valid_event_preserves_additive_fields():
    e=valid_event();e["data"]["quality"]={"level":"estimated"}
    assert validate_tdl_event(e).data["quality"]["level"]=="estimated"
@pytest.mark.parametrize("version",["2.0.0","1.0","01.0.0","1.0.0-beta"])
def test_schema_version(version):
    e=valid_event();e["ung"]["schema_version"]=version
    with pytest.raises(ValidationError):validate_tdl_event(e)
def test_missing_governance_rejected():
    e=valid_event();del e["ung"]["purpose"]
    with pytest.raises(ValidationError):validate_tdl_event(e)
def test_unknown_classification_rejected():
    e=valid_event();e["ung"]["classification"]="unclassified-ish"
    with pytest.raises(ValidationError):validate_tdl_event(e)
def test_duplicate_audience_rejected():
    e=valid_event();e["ung"]["audience"]=["ung-atlas","ung-atlas"]
    with pytest.raises(ValidationError):validate_tdl_event(e)
def test_timezone_required():
    e=valid_event();e["time"]="2026-11-28T18:30:00"
    with pytest.raises(ValidationError):validate_tdl_event(e)
def test_nested_credentials_rejected():
    e=valid_event();e["data"]["nested"]={"access_token":"never"}
    with pytest.raises(ValidationError,match="credential-bearing"):validate_tdl_event(e)
