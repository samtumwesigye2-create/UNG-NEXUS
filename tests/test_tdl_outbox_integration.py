import copy
import json
import pytest
from fastapi import HTTPException
import app as nexus

class FakeCursor:
    def __init__(self, row=None): self.row=row
    def fetchone(self): return self.row

class FakeDB:
    def __init__(self):
        self.events={}
        self.idempotency={}
        self.messages={}
        self.outbox={}
    def __call__(self): return FakeConnection(self)

class FakeConnection:
    def __init__(self, db): self.db=db; self.snapshot=None
    def __enter__(self):
        self.snapshot=copy.deepcopy((self.db.events,self.db.idempotency,self.db.messages,self.db.outbox))
        return self
    def __exit__(self, typ, value, tb):
        if typ:
            self.db.events,self.db.idempotency,self.db.messages,self.db.outbox=self.snapshot
        return False
    def execute(self, sql, params=()):
        if "INSERT INTO nexus_tdl_events" in sql:
            event_id, idem, producer, payload, created=params
            if event_id in self.db.events or idem in self.db.idempotency: return FakeCursor()
            row={"event_id":event_id,"idempotency_key":idem,"producer_id":producer,"payload":getattr(payload,"obj",payload)}
            self.db.events[event_id]=row;self.db.idempotency[idem]=event_id
            return FakeCursor({"event_id":event_id})
        if "SELECT event_id,idempotency_key,producer_id,payload FROM nexus_tdl_events" in sql:
            event_id, idem=params
            key=event_id if event_id in self.db.events else self.db.idempotency.get(idem)
            return FakeCursor(copy.deepcopy(self.db.events.get(key)))
        if "INSERT INTO nexus_messages" in sql:
            message_id=params[0];self.db.messages[message_id]=params;return FakeCursor()
        if "INSERT INTO nexus_outbox" in sql:
            message_id=params[0];self.db.outbox[message_id]=params;return FakeCursor()
        raise AssertionError("Unexpected SQL in isolated route test: "+sql)

def event(audience=None):
    return {"specversion":"1.0","id":"evt-2026-000001","source":"urn:ung:draco","type":"org.ung.draco.observation.detected","time":"2026-11-28T18:30:00Z","datacontenttype":"application/json","dataschema":"urn:ung:schema:draco.observation.detected:1.0.0","ung":{"schema_version":"1.2.3","producer_id":"janus:service:ung-draco","audience":audience or ["ung-atlas"],"classification":"internal","policy_version":"ung-data-policy:1","purpose":"authorized_observation_fusion","correlation_id":"corr-001","idempotency_key":"draco:obs-1:detected:v1"},"data":{"observation_id":"obs-1"}}

@pytest.fixture
def configured(monkeypatch):
    db=FakeDB()
    monkeypatch.setattr(nexus,"conn",db)
    monkeypatch.setattr(nexus,"auth",lambda permission,authorization: {"id":"janus:service:ung-draco","permissions":["nexus.events.write","nexus.events.audience:ung-atlas","nexus.events.audience:ung-mesh","nexus.events.classification:internal","nexus.events.purpose:authorized_observation_fusion"]})
    monkeypatch.setattr(nexus,"pulsar_transport_auth_ready",lambda:True)
    monkeypatch.setattr(nexus,"PULSAR_BASE_URL","https://pulsar.invalid")
    monkeypatch.setenv("NEXUS_TDL_AUDIENCE_TARGETS_JSON",json.dumps({"ung-atlas":"UNG-ATLAS","ung-mesh":"UNG-MESH"}))
    return db

def test_canonical_acceptance_atomically_creates_event_message_and_outbox(configured):
    result=nexus.accept_tdl_event(event(),"Bearer synthetic")
    assert result["accepted"] is True and result["duplicate"] is False
    assert len(configured.events)==1 and len(configured.messages)==1 and len(configured.outbox)==1
    queued=next(iter(configured.outbox.values()))
    assert queued[0] in configured.messages

def test_exact_duplicate_does_not_create_second_outbox(configured):
    first=nexus.accept_tdl_event(event(),"Bearer synthetic")
    second=nexus.accept_tdl_event(event(),"Bearer synthetic")
    assert first["outbox_message_ids"]==second["outbox_message_ids"] or second["outbox_message_ids"]==[]
    assert second["duplicate"] is True
    assert len(configured.outbox)==1

def test_multi_audience_fanout_uses_distinct_stable_ids(configured):
    result=nexus.accept_tdl_event(event(["ung-atlas","ung-mesh"]),"Bearer synthetic")
    assert result["audience_count"]==2
    assert len(set(result["outbox_message_ids"]))==2
    assert len(configured.outbox)==2

def test_missing_audience_mapping_fails_closed_before_persistence(configured,monkeypatch):
    monkeypatch.setenv("NEXUS_TDL_AUDIENCE_TARGETS_JSON","{}")
    with pytest.raises(HTTPException) as exc:
        nexus.accept_tdl_event(event(),"Bearer synthetic")
    assert exc.value.status_code==503
    assert configured.events=={} and configured.outbox=={}

def test_idempotency_collision_rolls_back_without_new_delivery(configured):
    nexus.accept_tdl_event(event(),"Bearer synthetic")
    changed=event();changed["id"]="evt-2026-000002"
    with pytest.raises(HTTPException) as exc:
        nexus.accept_tdl_event(changed,"Bearer synthetic")
    assert exc.value.status_code==409
    assert len(configured.events)==1 and len(configured.outbox)==1
