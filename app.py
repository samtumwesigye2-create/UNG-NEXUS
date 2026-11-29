from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, HttpUrl
from uuid import uuid4, uuid5, NAMESPACE_URL
from datetime import datetime, timezone, timedelta
import json, os, time, psycopg, urllib.error, urllib.request, hmac, threading
from psycopg.rows import dict_row
from interop import NexusEnvelope, connectors
from pulsar_transport import relay as relay_to_pulsar
from pydantic import ValidationError
from tdl_contract import validate_tdl_event
from tdl_policy import authorize_tdl_event
app=FastAPI(title='UNG-NEXUS',version='0.6.2');DB=os.getenv('DATABASE_URL','');JANUS_BASE_URL=os.getenv('JANUS_BASE_URL','https://ung-iam-production.up.railway.app').rstrip('/');APOLLO_BASE_URL=os.getenv('APOLLO_BASE_URL','').rstrip('/');PULSAR_BASE_URL=os.getenv('PULSAR_BASE_URL','').rstrip('/');GOVBRIDGE_BASE_URL=os.getenv('GOVBRIDGE_BASE_URL','').rstrip('/');INTERNAL_SERVICE_TOKEN=os.getenv('NEXUS_INTERNAL_SERVICE_TOKEN','').strip();MESH_SERVICE_TOKEN=os.getenv('MESH_SERVICE_TOKEN','').strip();DELIVERY_TIMEOUT=float(os.getenv('NEXUS_DELIVERY_TIMEOUT','8'));DELIVERY_RETRIES=max(1,min(5,int(os.getenv('NEXUS_DELIVERY_RETRIES','3'))));OUTBOX_POLL_SECONDS=max(.5,float(os.getenv('NEXUS_OUTBOX_POLL_SECONDS','1')));OUTBOX_LEASE_SECONDS=max(10,int(os.getenv('NEXUS_OUTBOX_LEASE_SECONDS','30')));OUTBOX_MAX_ATTEMPTS=max(1,int(os.getenv('NEXUS_OUTBOX_MAX_ATTEMPTS','8')));_outbox_started=False;_outbox_lock=threading.Lock()
def auth(permission,authorization):
 if not authorization or not authorization.lower().startswith('bearer '):raise HTTPException(401,'JANUS bearer token required')
 token=authorization.split(' ',1)[1].strip()
 if INTERNAL_SERVICE_TOKEN and hmac.compare_digest(token,INTERNAL_SERVICE_TOKEN):return {'id':'internal-service','permissions':['platform:service'],'auth_source':'nexus-internal-service-token'}
 req=urllib.request.Request(JANUS_BASE_URL+'/v1/auth/introspect',data=b'',method='POST',headers={'Authorization':authorization,'User-Agent':'UNG-NEXUS/0.6.0'})
 try:
  with urllib.request.urlopen(req,timeout=5) as r:data=json.loads(r.read().decode())
 except urllib.error.HTTPError as e:
  if e.code in (401,403):raise HTTPException(401,'JANUS token invalid or expired')
  raise HTTPException(503,'JANUS authorization unavailable')
 except Exception:raise HTTPException(503,'JANUS authorization unavailable')
 principal=data.get('principal') or {};perms=set(principal.get('permissions') or [])
 if permission not in perms and 'ung.admin' not in perms and 'platform:service' not in perms:raise HTTPException(403,f'Missing JANUS permission: {permission}')
 return principal
def conn():return psycopg.connect(DB,row_factory=dict_row)
def utcnow():return datetime.now(timezone.utc)
def run_apollo_acceptance_probe():
 if not APOLLO_BASE_URL or not DB:return
 t=utcnow();status='failed';code=None;mid=None;error=None
 try:
  req=urllib.request.Request(APOLLO_BASE_URL+'/v1/nexus/acceptance',data=b'',method='POST',headers={'User-Agent':'UNG-NEXUS/0.6.0'})
  with urllib.request.urlopen(req,timeout=DELIVERY_TIMEOUT) as r:
   code=int(r.status);body=json.loads(r.read().decode() or '{}');mid=body.get('message_id');status='passed' if 200<=code<300 and body.get('accepted') else 'failed'
 except urllib.error.HTTPError as e:code=int(e.code);error=f'http_{e.code}'
 except Exception as e:error=type(e).__name__
 try:
  with conn() as c:c.execute('INSERT INTO nexus_acceptance_checks(id,target_system,status,response_code,message_id,error,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s)',(str(uuid4()),'UNG-APOLLO',status,code,mid,error,t))
 except Exception:pass
@app.on_event('startup')
def init():
 if not DB:return
 with conn() as c:
  c.execute('CREATE TABLE IF NOT EXISTS nexus_endpoints(id UUID PRIMARY KEY,name TEXT UNIQUE,base_url TEXT,system_id TEXT,enabled BOOLEAN,created_at TIMESTAMPTZ)');c.execute('CREATE TABLE IF NOT EXISTS nexus_messages(id UUID PRIMARY KEY,source_system TEXT,target_system TEXT,message_type TEXT,payload JSONB,status TEXT,created_at TIMESTAMPTZ)');c.execute('CREATE TABLE IF NOT EXISTS nexus_acceptance_checks(id UUID PRIMARY KEY,target_system TEXT,status TEXT,response_code INTEGER,message_id TEXT,error TEXT,created_at TIMESTAMPTZ)');c.execute('CREATE TABLE IF NOT EXISTS nexus_tdl_events(event_id TEXT PRIMARY KEY,idempotency_key TEXT NOT NULL UNIQUE,producer_id TEXT NOT NULL,payload JSONB NOT NULL,created_at TIMESTAMPTZ NOT NULL)');c.execute('''CREATE TABLE IF NOT EXISTS nexus_outbox(message_id TEXT PRIMARY KEY,envelope JSONB NOT NULL,status TEXT NOT NULL DEFAULT 'pending',attempts INTEGER NOT NULL DEFAULT 0,max_attempts INTEGER NOT NULL DEFAULT 8,next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),lease_until TIMESTAMPTZ,last_error TEXT,response_code INTEGER,created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())''');c.execute('CREATE INDEX IF NOT EXISTS idx_nexus_outbox_due ON nexus_outbox(status,next_attempt_at,lease_until)');c.execute('''CREATE TABLE IF NOT EXISTS nexus_outbox_dlq(message_id TEXT PRIMARY KEY,envelope JSONB NOT NULL,attempts INTEGER NOT NULL,last_error TEXT,dead_lettered_at TIMESTAMPTZ NOT NULL DEFAULT NOW())''')
  for sql in ['ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS response_code INTEGER','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS delivery_error TEXT','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS delivered_at TIMESTAMPTZ','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS direction TEXT NOT NULL DEFAULT \'outbound\'','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS principal_id TEXT','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS correlation_id TEXT','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS trace_id TEXT','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS schema_version TEXT NOT NULL DEFAULT \'1.0\'','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS priority INTEGER NOT NULL DEFAULT 50','ALTER TABLE nexus_messages ADD COLUMN IF NOT EXISTS classification TEXT NOT NULL DEFAULT \'internal\'']:c.execute(sql)
  if APOLLO_BASE_URL:c.execute('INSERT INTO nexus_endpoints(id,name,base_url,system_id,enabled,created_at) VALUES(%s,%s,%s,%s,true,%s) ON CONFLICT(name) DO UPDATE SET base_url=EXCLUDED.base_url,system_id=EXCLUDED.system_id,enabled=true',(str(uuid4()),'UNG-APOLLO',APOLLO_BASE_URL+'/v1/nexus/inbound','UNG-APOLLO',utcnow()))
 run_apollo_acceptance_probe()
 if pulsar_transport_auth_ready():start_outbox_worker()
class EndpointIn(BaseModel):name:str;base_url:HttpUrl;system_id:str;enabled:bool=True
class MessageIn(BaseModel):source_system:str;target_system:str;message_type:str;payload:dict;message_id:str|None=None;correlation_id:str|None=None;trace_id:str|None=None;schema_version:str='1.0';priority:int=50;classification:str='internal';connector:str|None=None
@app.get('/')
def root():return {'service':'UNG-NEXUS','status':'online','version':'0.6.0','transport':pulsar_transport_mode(),'acceptance':'/v1/acceptance/status','docs':'/docs'}
@app.get('/health')
def health():return {'status':'ok','service':'UNG-NEXUS','version':'0.6.1','connectors':len(connectors._connectors),'pulsar_transport':pulsar_transport_auth_ready(),'pulsar_transport_mode':pulsar_transport_mode(),'govbridge_configured':bool(GOVBRIDGE_BASE_URL)}
@app.get('/ready')
def ready():
 try:
  with conn() as c:c.execute('SELECT 1');probe=c.execute("SELECT status,response_code,message_id,error,created_at FROM nexus_acceptance_checks WHERE target_system='UNG-APOLLO' ORDER BY created_at DESC LIMIT 1").fetchone()
  return {'status':'ready','database':'connected','janus':JANUS_BASE_URL,'pulsar':PULSAR_BASE_URL or None,'pulsar_configured':pulsar_transport_auth_ready(),'pulsar_transport_mode':pulsar_transport_mode(),'apollo_registered':bool(APOLLO_BASE_URL),'apollo_acceptance':probe}
 except Exception:return {'status':'degraded','database':'unavailable','janus':JANUS_BASE_URL,'pulsar':PULSAR_BASE_URL or None,'pulsar_configured':bool(PULSAR_BASE_URL),'apollo_registered':False,'apollo_acceptance':None}
@app.get('/v1/system')
def system():return {'system_id':'UNG-NEXUS','domain':'integration-interoperability','capabilities':['endpoint-registry','message-routing','inbound-gateway','pulsar-transport','outbound-http-delivery','integration-audit','standard-envelope','connector-registry','vendor-adapters','idempotent-inbound','idempotent-outbound','retry','janus-bearer-auth','apollo-route','apollo-acceptance-probe','uganda-government-bridge']}
@app.get('/v1/acceptance/status')
def acceptance_status():
 try:
  with conn() as c:row=c.execute("SELECT target_system,status,response_code,message_id,error,created_at FROM nexus_acceptance_checks WHERE target_system='UNG-APOLLO' ORDER BY created_at DESC LIMIT 1").fetchone()
  return {'service':'UNG-NEXUS','target':'UNG-APOLLO','check':row}
 except Exception as e:raise HTTPException(503,f'acceptance_status_unavailable:{type(e).__name__}')
@app.get('/v1/endpoints')
def endpoints(authorization:str|None=Header(None)):
 auth('nexus.endpoints.read',authorization)
 with conn() as c:return c.execute('SELECT * FROM nexus_endpoints ORDER BY created_at DESC').fetchall()
@app.post('/v1/endpoints',status_code=201)
def add_endpoint(b:EndpointIn,authorization:str|None=Header(None)):
 auth('nexus.endpoints.write',authorization)
 with conn() as c:return c.execute('INSERT INTO nexus_endpoints VALUES(%s,%s,%s,%s,%s,%s) RETURNING *',(str(uuid4()),b.name,str(b.base_url),b.system_id,b.enabled,utcnow())).fetchone()
@app.get('/v1/connectors')
def list_connectors(authorization:str|None=Header(None)):
 auth('nexus.endpoints.read',authorization);return {'connectors':[{'name':c.name,'kind':c.kind,'capabilities':sorted(c.capabilities),'enabled':c.enabled} for c in connectors._connectors.values()]}
@app.get('/v1/connectors/discover/{capability}')
def discover_connectors(capability:str,authorization:str|None=Header(None)):
 auth('nexus.endpoints.read',authorization);return {'capability':capability,'connectors':[{'name':c.name,'kind':c.kind,'capabilities':sorted(c.capabilities)} for c in connectors.discover(capability)]}
@app.get('/v1/messages')
def messages(authorization:str|None=Header(None)):
 auth('nexus.messages.read',authorization)
 with conn() as c:return c.execute('SELECT * FROM nexus_messages ORDER BY created_at DESC LIMIT 500').fetchall()
def deliver(url,envelope,authorization):
 body=json.dumps(envelope,separators=(',',':')).encode();last_error=None;last_code=None
 for attempt in range(1,DELIVERY_RETRIES+1):
  req=urllib.request.Request(url,data=body,method='POST',headers={'Content-Type':'application/json','Authorization':authorization,'User-Agent':'UNG-NEXUS/0.6.0'})
  try:
   with urllib.request.urlopen(req,timeout=DELIVERY_TIMEOUT) as r:
    code=int(r.status)
    if 200<=code<300:return True,attempt,code,None
    last_code=code;last_error=f'http_{code}'
  except urllib.error.HTTPError as e:
   last_code=int(e.code);last_error=f'http_{e.code}'
   if 400<=e.code<500 and e.code not in (408,429):break
  except Exception as e:last_error=type(e).__name__
  if attempt<DELIVERY_RETRIES:time.sleep(min(.25*(2**(attempt-1)),1.0))
 return False,attempt,last_code,last_error

def pulsar_transport_mode():
 from lagrange_transport import LAGRANGE_BASE_URL,LAGRANGE_SECRET
 if LAGRANGE_BASE_URL and LAGRANGE_SECRET:return 'LAGRANGE'
 if PULSAR_BASE_URL and INTERNAL_SERVICE_TOKEN:return 'direct-PULSAR'
 return 'unconfigured'

def pulsar_transport_auth_ready():
 return pulsar_transport_mode()!='unconfigured'

def outbox_message_state(result):
 nested=result.get('result') if isinstance(result,dict) and isinstance(result.get('result'),dict) else result
 return 'queued' if isinstance(nested,dict) and nested.get('status') in ('queued','duplicate') else 'submitted'

def outbox_retry_delay(attempt):
 return min(300,2**max(0,int(attempt)-1))

def run_outbox_once(batch_size=25):
 now=utcnow();lease=now+timedelta(seconds=OUTBOX_LEASE_SECONDS)
 with conn() as c:
  rows=c.execute("SELECT message_id,envelope,attempts,max_attempts FROM nexus_outbox WHERE ((status IN ('pending','retry') AND next_attempt_at<=%s) OR (status='processing' AND (lease_until IS NULL OR lease_until<=%s))) ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED",(now,now,batch_size)).fetchall()
  claimed=[]
  for row in rows:
   attempts=int(row['attempts'] or 0)+1
   c.execute("UPDATE nexus_outbox SET status='processing',attempts=%s,lease_until=%s,updated_at=%s WHERE message_id=%s",(attempts,lease,now,row['message_id']))
   claimed.append({**row,'attempts':attempts})
 for row in claimed:
  envelope=row['envelope']
  if isinstance(envelope,str):envelope=json.loads(envelope)
  ok,relay_attempts,code,error,result=relay_to_pulsar(envelope,'Bearer '+INTERNAL_SERVICE_TOKEN if INTERNAL_SERVICE_TOKEN else '')
  if ok:
   state=outbox_message_state(result)
   with conn() as c:
    c.execute("UPDATE nexus_outbox SET status='submitted',response_code=%s,last_error=NULL,lease_until=NULL,updated_at=%s WHERE message_id=%s",(code,utcnow(),row['message_id']))
    c.execute("UPDATE nexus_messages SET status=%s,attempts=%s,response_code=%s,delivery_error=NULL WHERE id=%s",(state,row['attempts'],code,row['message_id']))
  else:
   permanent=bool(error and error.startswith('http_') and error not in ('http_408','http_429') and error not in ('http_500','http_502','http_503','http_504'))
   exhausted=int(row['attempts'])>=int(row['max_attempts'])
   if permanent or exhausted:
    with conn() as c:
     c.execute("INSERT INTO nexus_outbox_dlq(message_id,envelope,attempts,last_error) VALUES(%s,%s,%s,%s) ON CONFLICT(message_id) DO UPDATE SET attempts=EXCLUDED.attempts,last_error=EXCLUDED.last_error",(row['message_id'],psycopg.types.json.Jsonb(envelope),row['attempts'],error or 'delivery_failed'))
     c.execute("UPDATE nexus_outbox SET status='dead-letter',last_error=%s,response_code=%s,lease_until=NULL,updated_at=%s WHERE message_id=%s",(error,code,utcnow(),row['message_id']))
     c.execute("UPDATE nexus_messages SET status='dead-letter',attempts=%s,response_code=%s,delivery_error=%s WHERE id=%s",(row['attempts'],code,error,row['message_id']))
   else:
    delay=outbox_retry_delay(row['attempts']);next_at=utcnow()+timedelta(seconds=delay)
    with conn() as c:
     c.execute("UPDATE nexus_outbox SET status='retry',next_attempt_at=%s,last_error=%s,response_code=%s,lease_until=NULL,updated_at=%s WHERE message_id=%s",(next_at,error,code,utcnow(),row['message_id']))
     c.execute("UPDATE nexus_messages SET status='retry',attempts=%s,response_code=%s,delivery_error=%s WHERE id=%s",(row['attempts'],code,error,row['message_id']))
 return len(claimed)

def _outbox_loop():
 while True:
  try:run_outbox_once()
  except Exception as exc:print('NEXUS_OUTBOX error='+type(exc).__name__,flush=True)
  time.sleep(OUTBOX_POLL_SECONDS)

def start_outbox_worker():
 global _outbox_started
 with _outbox_lock:
  if _outbox_started:return
  _outbox_started=True
  threading.Thread(target=_outbox_loop,name='nexus-durable-outbox',daemon=True).start()


@app.post('/v1/events',status_code=202)
def accept_tdl_event(event:dict,authorization:str|None=Header(None)):
 principal=auth('nexus.events.write',authorization)
 if 'nexus.events.write' not in set(principal.get('permissions') or []):
  raise HTTPException(403,'explicit JANUS permission nexus.events.write required')
 try:
  parsed=validate_tdl_event(event)
  producer_id=authorize_tdl_event(principal,parsed)
 except ValidationError:
  raise HTTPException(422,'invalid_ung_tdl_event')
 except ValueError as exc:
  raise HTTPException(403,str(exc))
 try:
  audience_targets=json.loads(os.getenv('NEXUS_TDL_AUDIENCE_TARGETS_JSON','{}'))
 except Exception:
  raise HTTPException(503,'tdl_audience_target_mapping_invalid')
 if not isinstance(audience_targets,dict):
  raise HTTPException(503,'tdl_audience_target_mapping_invalid')
 targets={}
 for audience in parsed.ung.audience:
  target=audience_targets.get(audience)
  if not isinstance(target,str) or not target.strip():
   raise HTTPException(503,'tdl_audience_target_not_configured')
  targets[audience]=target.strip()
 if not pulsar_transport_auth_ready():
  raise HTTPException(503,'pulsar_transport_auth_not_configured')
 payload=parsed.model_dump(mode='json')
 accepted_ids=[]
 duplicate=False
 with conn() as c:
  inserted=c.execute('INSERT INTO nexus_tdl_events(event_id,idempotency_key,producer_id,payload,created_at) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING event_id',(parsed.id,parsed.ung.idempotency_key,producer_id,psycopg.types.json.Jsonb(payload),utcnow())).fetchone()
  if not inserted:
   existing=c.execute('SELECT event_id,idempotency_key,producer_id,payload FROM nexus_tdl_events WHERE event_id=%s OR idempotency_key=%s',(parsed.id,parsed.ung.idempotency_key)).fetchone()
   if not existing or existing['event_id']!=parsed.id or existing['idempotency_key']!=parsed.ung.idempotency_key or existing['producer_id']!=producer_id or existing['payload']!=payload:
    raise HTTPException(409,'event_id_or_idempotency_key_conflict')
   duplicate=True
  else:
   for audience,target in targets.items():
    message_id=str(uuid5(NAMESPACE_URL,'ung-tdl:'+parsed.id+':'+audience))
    envelope=NexusEnvelope(parsed.source,target,parsed.type,payload,message_id,parsed.ung.correlation_id,None,parsed.ung.schema_version,50,parsed.ung.classification).to_dict()
    c.execute('INSERT INTO nexus_messages(id,source_system,target_system,message_type,payload,status,created_at,attempts,response_code,delivery_error,delivered_at,direction,principal_id,correlation_id,trace_id,schema_version,priority,classification) VALUES(%s,%s,%s,%s,%s,%s,%s,0,NULL,NULL,NULL,%s,%s,%s,NULL,%s,50,%s)',(message_id,parsed.source,target,parsed.type,psycopg.types.json.Jsonb(payload),'queued',utcnow(),'outbound',producer_id,parsed.ung.correlation_id,parsed.ung.schema_version,parsed.ung.classification))
    c.execute('INSERT INTO nexus_outbox(message_id,envelope,status,attempts,max_attempts,next_attempt_at,created_at,updated_at) VALUES(%s,%s,%s,0,%s,%s,%s,%s)',(message_id,psycopg.types.json.Jsonb(envelope),'pending',OUTBOX_MAX_ATTEMPTS,utcnow(),utcnow(),utcnow()))
    accepted_ids.append(message_id)
 return {'accepted':True,'duplicate':duplicate,'event_id':parsed.id,'status':'durably_accepted' if duplicate else 'queued','outbox_message_ids':accepted_ids,'audience_count':len(targets)}

@app.post('/v1/inbound',status_code=202)
def inbound(b:MessageIn,authorization:str|None=Header(None)):
 principal=auth('nexus.messages.write',authorization);env=NexusEnvelope(b.source_system,b.target_system,b.message_type,b.payload,b.message_id or str(uuid4()),b.correlation_id,b.trace_id,b.schema_version,b.priority,b.classification);d=env.to_dict();created=utcnow()
 with conn() as c:
  existing=c.execute('SELECT * FROM nexus_messages WHERE id=%s',(d['message_id'],)).fetchone()
  if existing:return {'accepted':True,'duplicate':True,'message':existing}
  row=c.execute('INSERT INTO nexus_messages(id,source_system,target_system,message_type,payload,status,created_at,direction,principal_id,correlation_id,trace_id,schema_version,priority,classification) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *',(d['message_id'],b.source_system,b.target_system,b.message_type,psycopg.types.json.Jsonb(b.payload),'accepted',created,'inbound',str(principal.get('id') or ''),d['correlation_id'],d['trace_id'],d['schema_version'],d['priority'],d['classification'])).fetchone()
 return {'accepted':True,'duplicate':False,'message':row}
@app.post('/v1/messages',status_code=202)
def route_message(b:MessageIn,authorization:str|None=Header(None)):
 principal=auth('nexus.messages.write',authorization);env=NexusEnvelope(b.source_system,b.target_system,b.message_type,b.payload,b.message_id or str(uuid4()),b.correlation_id,b.trace_id,b.schema_version,b.priority,b.classification);d=env.to_dict();created=utcnow()
 with conn() as c:
  existing=c.execute('SELECT * FROM nexus_messages WHERE id=%s',(d['message_id'],)).fetchone()
  if existing:return {'accepted':True,'duplicate':True,'message':existing}
 if b.connector:
  adapter=connectors.get(b.connector)
  if not adapter:raise HTTPException(404,'connector_not_found_or_disabled')
  result=adapter.send(env);return {'message_id':d['message_id'],'connector':b.connector,'result':result,'envelope':d}
 if b.target_system.startswith('GOU-'):
  if not GOVBRIDGE_BASE_URL:status='unroutable';attempts=0;code=None;error='govbridge_not_configured';delivered_at=None
  else:ok,attempts,code,error=deliver(GOVBRIDGE_BASE_URL+'/v1/bridge',d,authorization);status='delivered' if ok else 'failed';delivered_at=utcnow() if ok else None
 elif b.target_system in ('MACHINE-MIND','UNG-MESH'):
  with conn() as c:target=c.execute('SELECT * FROM nexus_endpoints WHERE system_id=%s AND enabled=true ORDER BY created_at DESC LIMIT 1',(b.target_system,)).fetchone()
  out_auth='Bearer '+MESH_SERVICE_TOKEN if b.target_system=='UNG-MESH' and MESH_SERVICE_TOKEN else authorization
  if not target:status='unroutable';attempts=0;code=None;error='no_enabled_endpoint';delivered_at=None
  else:ok,attempts,code,error=deliver(target['base_url'],d,out_auth);status='delivered' if ok else 'failed';delivered_at=utcnow() if ok else None
 elif pulsar_transport_auth_ready():
  if not pulsar_transport_auth_ready():raise HTTPException(503,'pulsar_transport_auth_not_configured')
  with conn() as c:
   existing=c.execute('SELECT * FROM nexus_messages WHERE id=%s',(d['message_id'],)).fetchone()
   if existing:return {'accepted':True,'duplicate':True,'message':existing}
   row=c.execute('INSERT INTO nexus_messages(id,source_system,target_system,message_type,payload,status,created_at,attempts,response_code,delivery_error,delivered_at,direction,principal_id,correlation_id,trace_id,schema_version,priority,classification) VALUES(%s,%s,%s,%s,%s,%s,%s,0,NULL,NULL,NULL,%s,%s,%s,%s,%s,%s,%s) RETURNING *',(d['message_id'],b.source_system,b.target_system,b.message_type,psycopg.types.json.Jsonb(b.payload),'queued',created,'outbound',str(principal.get('id') or ''),d['correlation_id'],d['trace_id'],d['schema_version'],d['priority'],d['classification'])).fetchone()
   c.execute('INSERT INTO nexus_outbox(message_id,envelope,status,attempts,max_attempts,next_attempt_at,created_at,updated_at) VALUES(%s,%s,%s,0,%s,%s,%s,%s)',(d['message_id'],psycopg.types.json.Jsonb(d),'pending',OUTBOX_MAX_ATTEMPTS,created,created,created))
  return {'accepted':True,'duplicate':False,'status':'queued','message_id':d['message_id'],'target':b.target_system}
 else:
  with conn() as c:target=c.execute('SELECT * FROM nexus_endpoints WHERE system_id=%s AND enabled=true ORDER BY created_at DESC LIMIT 1',(b.target_system,)).fetchone()
  if not target:status='unroutable';attempts=0;code=None;error='no_enabled_endpoint';delivered_at=None
  else:ok,attempts,code,error=deliver(target['base_url'],d,authorization);status='delivered' if ok else 'failed';delivered_at=utcnow() if ok else None
 with conn() as c:return c.execute('INSERT INTO nexus_messages(id,source_system,target_system,message_type,payload,status,created_at,attempts,response_code,delivery_error,delivered_at,direction,principal_id,correlation_id,trace_id,schema_version,priority,classification) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *',(d['message_id'],b.source_system,b.target_system,b.message_type,psycopg.types.json.Jsonb(b.payload),status,created,attempts,code,error,delivered_at,'outbound',str(principal.get('id') or ''),d['correlation_id'],d['trace_id'],d['schema_version'],d['priority'],d['classification'])).fetchone()
