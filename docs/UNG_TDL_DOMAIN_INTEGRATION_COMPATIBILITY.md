# UNG-TDL Domain Integration & Compatibility Plan

**Audit date:** 2026-11-28  
**Branch:** `feature/ung-tdl-audit-baseline`  
**Milestone:** 5 of 8  
**Status:** Architecture-level integration plan; source inventory plus selected interface review.

## 1. Objective

Connect existing UNG domain systems through a governed common event contract without creating duplicate domain services. NEXUS owns routing and integration policy enforcement; JANUS owns identity; LAGRANGE owns authenticated relay; PULSAR owns durable delivery; ATLAS owns registry/capability discovery; EDGE owns offline edge execution and synchronization.

TDL is the shared exchange contract, not a replacement for domain logic, wireless access, radio control, identity, storage, or applications.

## 2. Reference topology

```text
Domain producers / EDGE
        |
        v
Producer adapter + schema validation
        |
        v
UNG-NEXUS (identity binding, policy, routing, receipts)
        |
        v
UNG-LAGRANGE (authenticated service relay)
        |
        v
UNG-PULSAR (durable queue, retry, DLQ, fan-out)
        |
        v
Authorized domain consumers
        |
        +--> processing acknowledgement / audit receipt
        |
        +--> SENTINEL operational/security audit
        |
        +--> VAULT protected evidence where authorized
```

Direct compatibility routes may remain temporarily where existing deployments depend on them, but every route must have a named owner, authorization rule, receipt semantics and retirement condition.

## 3. Domain integration matrix

| System | Domain owner / responsibility | TDL integration role | Required adapter contract | Boundary to preserve |
|---|---|---|---|---|
| UNG-CORE | Shared platform conventions | Common event metadata, health and audit conventions | Core event/health adapters | No second platform core |
| UNG-NEXUS | Integration gateway | Canonical ingress, validation, routing, policy and receipts | Canonical event ↔ NexusEnvelope | Sole integration authority |
| UNG-LAGRANGE | Authenticated relay | Signed service-to-service transport | Canonical event inside relay wrapper | No domain policy bypass |
| Data-relay-server- / PULSAR | Durable delivery | Queue, retry, idempotency, DLQ and fan-out | Delivery metadata + immutable event | No competing broker |
| UNG-IAM / JANUS | Identity authority | Principal references and permission decisions | Service-principal binding/introspection | No second IAM |
| UNG-ATLAS | Registry/capability/edge heartbeat | Discover approved producers and consumers | Registry metadata, health and capability schema | Registry data must be durable/authorized |
| UNG-EDGE | Edge runtime | Offline event capture and sync | Local event envelope, sequence, sync receipt | Preserve offline-first behavior |
| UNG-WAVE- | Wireless access and WAN networking | Network/link telemetry events | Link state and connectivity event | No TDL ownership of radio/network access |
| UNG-HERMES | Physical radio control | Radio state/configuration events | Radio event adapter | TDL does not issue physical radio commands |
| UNG-HORUS | Orbital calculations | Pass, position and Doppler events | Calculation version, source epoch, validity | HORUS remains calculation authority |
| UNG-DRACO | Observation/correlation/fusion | Observation and derived-event producer | Provenance-rich observation/fusion event | Preserve sensor source and uncertainty |
| UNG-CONSTELLATION | Satellite/remote sensor operations | Sensor telemetry producer | Device, calibration, acquisition time | Preserve sensor ownership |
| UNG-MESH | Common operating picture | Authorized report/sensor consumer and producer | Track/report with live-vs-simulated label | No false equivalence between simulated/live data |
| -UNG-SENTINEL | Security monitoring/incidents | Security event consumer and audit sink | Verified actor, event integrity, trace/policy | Audit cannot trust caller-supplied actor |
| UNG-VAULT | Protected evidence/storage | Evidence reference and protected retention | Opaque evidence reference + access policy | Document marking is not authorization |
| UNG-AEGIS | Detailed interface review pending | Candidate producer/consumer after contract review | To be established from repo interfaces | No inferred capability |
| UNG-ORION | Intelligence fusion | Candidate producer/consumer after contract review | To be established from repo interfaces | No inferred capability |
| UNG-NEMESIS | Continuity/recovery | Recovery-state and continuity events where appropriate | To be established from repo interfaces | No inferred capability |
| UNG-APOLLO | Acceptance/integration probes | Test/acceptance consumer | Contract test fixtures and probe receipts | Not a production source of truth |

The matrix uses the audited repository inventory. Candidate roles are not claims that an active production integration has been verified.

## 4. Integration sequencing

### Wave A — control-plane prerequisites
1. Finalize canonical schema and schema compatibility policy.
2. Bind producer identity through JANUS at authenticated ingress; never trust payload actor fields.
3. Verify ATLAS durable registry and endpoint/capability authorization.
4. Define policy-controlled audience, classification, purpose and retention.
5. Publish contract fixtures and compatibility matrix.

### Wave B — core transport path
1. Implement NEXUS canonical ingress and non-breaking NexusEnvelope adapter.
2. Carry the full canonical event through LAGRANGE without dropping governance attributes.
3. Make PULSAR persist event identity, idempotency, trace, classification and receipt state.
4. Return separate queued, delivered and processed acknowledgements.
5. Add SENTINEL audit events for policy decisions, redrive, administrative changes and failures.

### Wave C — domain adapters
1. Start with EDGE and one well-bounded domain producer (DRACO or HORUS) as pilot.
2. Add CONSTELLATION with device/calibration/time provenance.
3. Add WAVE and HERMES telemetry-only adapters, preserving their control boundaries.
4. Integrate MESH with explicit source freshness and simulation labels.
5. Add AEGIS, ORION, NEMESIS and APOLLO only after their actual interfaces and ownership are reviewed.

### Wave D — scale and migration
1. Add remaining consumers by allow-listed audience.
2. Run old and new envelope paths in shadow mode.
3. Compare event counts, IDs, policy decisions, delivery receipts and payload hashes.
4. Migrate one producer-consumer pair at a time.
5. Retire legacy paths only after evidence-based acceptance and rollback readiness.

## 5. Contract requirements per adapter

Every adapter must declare:
- producer and consumer system IDs;
- owning team/service and support contact in operational metadata;
- event types and schema versions;
- required permissions and allowed audiences;
- classification, purpose and retention rules;
- transport path and authentication mechanism;
- maximum payload size and rate limits;
- idempotency and ordering key;
- retryable/permanent error mapping;
- acknowledgement semantics;
- health/readiness and metrics;
- migration and rollback plan.

Adapters must validate at ingress and egress. Unknown destination, disabled capability, missing permission, invalid schema, policy outage, or classification downgrade must fail closed.

## 6. Integration ownership and change control

- Domain owners approve semantics and schema changes for their events.
- JANUS owners approve principal/permission changes.
- NEXUS owners approve routing and integration contract changes.
- Data governance owners approve classification, purpose, audience and retention policy.
- Security owners approve signing, key rotation, audit and incident handling.
- PULSAR owners approve queue, retry, DLQ and replay behavior.
- No adapter may directly write another domain's authoritative database unless an explicit, reviewed contract permits it.
- No shared database schema is assumed across repositories.

## 7. Observability and receipts

Propagate event ID, correlation ID, causation ID, trace context, producer principal, schema version, target and delivery attempt across every hop. Avoid sensitive payload logging.

Metrics:
- ingress accepted/rejected by stable reason;
- schema validation failures by schema version;
- authorization/policy denials;
- queue depth and oldest age;
- delivery latency and retry count;
- duplicate suppression;
- DLQ count/age/redrive;
- consumer processing latency and failures;
- edge offline backlog and synchronization lag.

Receipts must identify the boundary that issued them and the state actually achieved. A PULSAR queue receipt is not a consumer business-processing receipt.

## 8. Go/no-go gates

A domain adapter may enter production only after:
1. schema contract and owner approved;
2. JANUS identity and permissions tested;
3. classification/purpose/audience policy tested;
4. idempotency and retry behavior tested;
5. outage and replay behavior tested;
6. observability and audit verified;
7. migration/rollback documented;
8. deployment and runtime configuration verified.

## 9. Known blockers carried forward

- PULSAR reviewed worker wiring appears specialized to MACHINE-MIND; generic destination dispatch must be demonstrated before broad fan-out is assumed.
- LAGRANGE nonce replay protection is process-local in the inspected service.
- PULSAR DLQ idempotency lookup does not include idempotency key in the inspected DLQ query.
- ATLAS registry durability and authorization require remediation/verification.
- EDGE and PULSAR retry/priority semantics need a shared contract.
- AEGIS, ORION, NEMESIS and APOLLO interface ownership remains incomplete.

## 10. Limitations

This plan relies on the repository inventory and selected NEXUS, LAGRANGE, PULSAR and EDGE source inspection. It is not evidence of active deployment, production connectivity, successful end-to-end delivery or completed domain-owner sign-off.

**Milestone 5 conclusion:** integrate through explicit adapters and a governed NEXUS boundary; migrate incrementally while preserving every existing domain authority.
