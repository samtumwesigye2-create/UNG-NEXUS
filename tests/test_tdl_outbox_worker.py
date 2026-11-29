from datetime import datetime, timezone
import app as nexus

class Cursor:
    def __init__(self, rows=None): self.rows=rows or []
    def fetchall(self): return self.rows

class OutboxDB:
    def __init__(self):
        self.row={"message_id":"00000000-0000-5000-8000-000000000001","envelope":{"message_id":"00000000-0000-5000-8000-000000000001","source_system":"urn:ung:draco","target_system":"UNG-ATLAS","message_type":"org.ung.draco.observation.detected","payload":{"id":"evt-1"}},"attempts":0,"max_attempts":3,"status":"pending"}
        self.message={"status":"queued","attempts":0}
        self.dlq={}
    def __call__(self): return self
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def execute(self,sql,params=()):
        if sql.startswith("SELECT message_id,envelope,attempts,max_attempts FROM nexus_outbox"):
            return Cursor([dict(self.row)] if self.row["status"] in ("pending","retry","processing") else [])
        if sql.startswith("UPDATE nexus_outbox SET status='processing'"):
            attempts,lease,now,mid=params;self.row.update(status="processing",attempts=attempts);return Cursor()
        if sql.startswith("UPDATE nexus_outbox SET status='submitted'"):
            code,now,mid=params;self.row.update(status="submitted",response_code=code,last_error=None);return Cursor()
        if sql.startswith("UPDATE nexus_messages SET status=%s,attempts=%s,response_code=%s,delivery_error=NULL"):
            status,attempts,code,mid=params;self.message.update(status=status,attempts=attempts,response_code=code,delivery_error=None);return Cursor()
        if sql.startswith("UPDATE nexus_outbox SET status='retry'"):
            next_at,error,code,now,mid=params;self.row.update(status="retry",last_error=error,response_code=code);return Cursor()
        if sql.startswith("UPDATE nexus_messages SET status='retry'"):
            attempts,code,error,mid=params;self.message.update(status="retry",attempts=attempts,response_code=code,delivery_error=error);return Cursor()
        if sql.startswith("INSERT INTO nexus_outbox_dlq"):
            mid,envelope,attempts,error=params;self.dlq[mid]={"attempts":attempts,"error":error};return Cursor()
        if sql.startswith("UPDATE nexus_outbox SET status='dead-letter'"):
            error,code,now,mid=params;self.row.update(status="dead-letter",last_error=error);return Cursor()
        if sql.startswith("UPDATE nexus_messages SET status='dead-letter'"):
            attempts,code,error,mid=params;self.message.update(status="dead-letter",attempts=attempts,delivery_error=error);return Cursor()
        raise AssertionError("Unexpected SQL: "+sql)

def test_outbox_ack_marks_message_queued(monkeypatch):
    db=OutboxDB();monkeypatch.setattr(nexus,"conn",db)
    monkeypatch.setattr(nexus,"relay_to_pulsar",lambda envelope,auth:(True,1,202,None,{"status":"queued"}))
    assert nexus.run_outbox_once()==1
    assert db.row["status"]=="submitted"
    assert db.message["status"]=="queued"

def test_transient_transport_failure_is_retried_then_acknowledged(monkeypatch):
    db=OutboxDB();monkeypatch.setattr(nexus,"conn",db)
    results=iter([(False,1,503,"http_503",{}),(True,1,202,None,{"status":"queued"})])
    monkeypatch.setattr(nexus,"relay_to_pulsar",lambda envelope,auth:next(results))
    nexus.run_outbox_once()
    assert db.row["status"]=="retry" and db.message["status"]=="retry"
    nexus.run_outbox_once()
    assert db.row["status"]=="submitted" and db.message["status"]=="queued"
    assert db.message["attempts"]==2

def test_permanent_transport_failure_dead_letters(monkeypatch):
    db=OutboxDB();monkeypatch.setattr(nexus,"conn",db)
    monkeypatch.setattr(nexus,"relay_to_pulsar",lambda envelope,auth:(False,1,401,"http_401",{}))
    nexus.run_outbox_once()
    assert db.row["status"]=="dead-letter"
    assert db.message["status"]=="dead-letter"
    assert len(db.dlq)==1
