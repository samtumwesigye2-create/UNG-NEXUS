# UNG-TDL Reliability, Resilience & Disaster Recovery Baseline

**Audit date:** 2026-11-28  
**Branch:** `feature/ung-tdl-audit-baseline`  
**Milestone:** 6 of 8  
**Status:** Reliability design baseline and source-level gap register; no runtime SLOs or recovery tests claimed.

## 1. Reliability objectives

The system should favor durable acceptance, explicit uncertainty and recoverable delivery over false success. The baseline is at-least-once delivery with idempotent consumers. Do not claim exactly-once end-to-end processing.

Proposed service objectives must be approved after production traffic and deployment data are measured. This audit does not invent numeric availability, latency, RPO or RTO commitments.

## 2. Failure domains and controls

| Failure domain | Expected failure | Required behavior |
|---|---|---|
| Producer | crash before/after publish | transactional outbox or durable local spool; stable event ID |
| NEXUS ingress | timeout or restart | durable acceptance receipt only after commit; sender retries same ID |
| JANUS | unavailable/introspection failure | fail closed for protected operations; bounded retry and clear policy-unavailable state |
| ATLAS | registry stale/unavailable | bounded cache with expiry; never treat stale/unknown destination as authorized |
| LAGRANGE | process restart/replica split | shared atomic nonce/replay store; key rotation and clock-skew controls |
| PULSAR queue DB | disk/full/corruption/lock | durable storage, health alarms, backup/restore, no false queued receipt |
| Destination | timeout or 5xx | retry with bounded exponential backoff and jitter; preserve idempotency |
| Consumer | crash during business effect | inbox/idempotency transaction with business state |
| Network/edge offline | prolonged disconnection | local durable queue, bounded storage, explicit sync backlog and recovery |
| Region/provider | full environment loss | tested backup restoration and documented alternate deployment |
| DLQ | poison message or repeated failure | authorized inspection/redrive, audit, quarantine and retention |

## 3. Source-level reliability findings

### 3.1 NEXUS
The reviewed NEXUS route can attempt synchronous downstream routing and persist a message after the route attempt. A crash between downstream acceptance and local persistence can leave the sender uncertain. Require stable downstream idempotency, durable outbox/acceptance ordering, and a receipt that distinguishes unknown outcome from confirmed queueing.

### 3.2 LAGRANGE
The inspected `app/main.py` stores replay nonces in process-local `_seen_nonces`. This state is not shared across replicas and is lost on restart. Move replay protection to a shared atomic store with TTL and uniqueness semantics. Include multi-replica and restart tests. Clock skew must be monitored and configured consistently.

The NEXUS adapter router also has a bounded in-memory replay cache; it is subject to the same restart/replica limitation.

### 3.3 PULSAR
The inspected SQLite store checks active queue rows by message ID or idempotency key, but its DLQ duplicate query checks only message ID. A retry using a new message ID but the same logical idempotency key can therefore evade the DLQ lookup. Maintain a durable idempotency ledger/tombstone across queued, delivered, failed and dead-lettered terminal states for the full deduplication window.

The delivery planner defines a bounded retry count and exponential delay, but the inspected store/worker integration must be verified to ensure all paths honor it. SQLite durability is only as strong as its volume, backup, locking and deployment configuration.

### 3.4 Generic dispatch
The reviewed PULSAR worker entrypoint filters MACHINE-MIND deliveries. NEXUS accepts a generic target and can enqueue, but the inspected worker path does not prove generic delivery to all target systems. Treat destination delivery as unverified until a generic allow-listed dispatcher or equivalent deployed worker is demonstrated.

### 3.5 EDGE
The repository inventory identifies a local SQLite queue and offline synchronization worker. The prior source review found retry attempts incremented on failures without a clearly enforced maximum/backoff in the inspected loop; the EDGE queue priority ordering also differs from PULSAR. Define shared retry, expiry, priority, capacity and dead-letter semantics. Validate disk-full and prolonged-offline behavior.

## 4. Delivery guarantees and state model

- Baseline transport guarantee: at-least-once.
- Event identity: immutable across retries, relay hops, replay and DLQ redrive.
- Idempotency: durable across active queue and terminal states; scope by producer + operation key + consumer where business semantics require.
- Ordering: per partition key only unless a domain explicitly funds and tests stronger guarantees.
- Acceptance: only after durable commit.
- Delivery: destination transport confirms receipt.
- Processing: destination application confirms business completion.
- Unknown outcome: explicit state when timeout occurs after a possible downstream commit.
- Exactly-once: not claimed; use transactional outbox/inbox for atomic business effects.

## 5. Retry and backpressure policy

Recommended baseline:
- Retry transient network failures, 429, and selected 5xx responses.
- Do not retry authentication/authorization failures, invalid schemas, invalid signatures, or permanent destination-not-found errors without configuration correction.
- Use exponential backoff with jitter, maximum delay, maximum attempts and maximum event age.
- Honor destination retry-after where present.
- Preserve stable event ID and idempotency key on every retry.
- Apply per-destination concurrency limits and circuit breakers.
- Apply ingress quotas and queue capacity limits by principal, classification and destination.
- When capacity is exhausted, reject before acceptance with a retryable overload response; never silently drop an accepted event.
- Prioritize control/critical traffic only under explicit policy; prevent starvation of lower priorities.
- Separate poison-message quarantine from ordinary transient retries.

Numeric limits must be configured from measured throughput and approved operational requirements.

## 6. Persistence, backup and recovery

For every durable store (NEXUS message ledger, PULSAR queue/DLQ/idempotency ledger, EDGE local queue, ATLAS registry, JANUS database and VAULT metadata), document:
- authoritative data owner;
- storage engine and volume lifecycle;
- encryption at rest and key dependency;
- backup schedule and retention;
- point-in-time recovery support;
- replication and consistency model;
- restore order and dependencies;
- integrity verification;
- recovery owner and escalation path.

Recovery sequence:
1. Restore identity and key-management dependencies (JANUS/KMS) under controlled access.
2. Restore authoritative registry/configuration and policy metadata.
3. Restore NEXUS event/receipt ledger and PULSAR queue/DLQ/idempotency state.
4. Restore domain services and their authoritative stores.
5. Reconnect EDGE nodes; reconcile local sequence and acknowledged IDs.
6. Resume dispatch in controlled batches with rate limits.
7. Verify duplicate suppression, ordering gaps, policy checks and consumer receipts.
8. Reconcile unresolved/unknown outcomes before replaying.
9. Publish recovery status and audit all administrative actions.

No RPO/RTO is assigned until owners verify backups, deployment topology and recovery exercises.

## 7. Disaster scenarios and exercises

| Exercise | Injected failure | Pass condition |
|---|---|---|
| NEXUS crash window | terminate after downstream accepts, before local receipt commit | same ID retry causes one business effect and eventual reconciled receipt |
| LAGRANGE restart | restart process with outstanding nonce/replay attempts | replay rejected across restart |
| LAGRANGE replica split | submit same signed nonce to two replicas concurrently | exactly one request proceeds |
| PULSAR disk full | exhaust queue volume | no false durable acceptance; alert and controlled recovery |
| DLQ idempotency | redrive/re-enqueue same logical key with new transport ID | duplicate suppressed or audited override required |
| Destination outage | sustained timeout/5xx | bounded retries, backoff, circuit breaker and DLQ transition |
| Consumer crash | crash during business transaction | inbox/outbox prevents duplicate business effect |
| EDGE offline | disconnect beyond normal sync window | local data retained, capacity alert, ordered reconciliation |
| Backup restore | restore isolated environment from backup | integrity checks pass and measured recovery time recorded |
| Key rotation | rotate service signing key during active traffic | old/new overlap works; revoked key rejected |
| JANUS outage | introspection unavailable | protected operations fail closed without corrupting queued work |
| ATLAS stale data | registry stale or unavailable | stale endpoint not treated as current authorization |

Run in isolated non-production environments first. Record evidence, build/version, injected fault, timestamps, event IDs, results and remediation.

## 8. Operational monitoring

Required dashboards and alerts:
- ingress accepted/rejected and reason codes;
- durable commit failures;
- queue depth, oldest event age and disk utilization;
- retry rate, attempt distribution and circuit-breaker state;
- delivery/processing latency by destination;
- unknown outcome count and age;
- duplicate suppression and idempotency conflicts;
- DLQ count, age, redrive and poison-message rates;
- LAGRANGE replay store health and clock skew;
- JANUS/ATLAS dependency availability and freshness;
- EDGE offline backlog, disk pressure and synchronization lag;
- backup freshness, restore-test age and integrity status.

Logs must carry IDs and stable error codes, not raw credentials or sensitive payloads.

## 9. Priority remediation register

| Priority | Action | Exit evidence |
|---|---|---|
| P0 | durable shared replay protection for LAGRANGE and adapter ingress | concurrent multi-replica + restart tests |
| P0 | PULSAR idempotency ledger includes DLQ and terminal states | DLQ/retry collision tests |
| P0 | generic PULSAR destination dispatcher verified/implemented | per-target end-to-end delivery receipts |
| P0 | NEXUS durable outbox/receipt ordering closes crash window | crash-injection test |
| P0 | production queue/database persistence and backup verified | deployment evidence + restore test |
| P1 | shared EDGE/PULSAR retry, priority and expiry contract | conformance suite |
| P1 | transactional consumer inbox/outbox for critical effects | crash/replay business-effect test |
| P1 | backpressure, quotas, circuit breakers and bounded storage | load/fault tests |
| P1 | ATLAS durable registry and freshness controls | restart/replica/authorization tests |
| P2 | measured SLO, RPO and RTO approval | operational baseline + signed owner approval |

## 10. Limitations

This is a source-level design review using inspected NEXUS, LAGRANGE, PULSAR and EDGE code plus prior audit findings. No production database, cloud volume, backup, replica topology, queue depth, runtime metrics, disaster recovery environment or live endpoint was inspected. No fault-injection or recovery exercise was executed.

**Milestone 6 conclusion:** the architecture can be made resilient by reusing existing queues and edge storage, but durable replay protection, idempotency across DLQ, generic dispatch, crash-safe receipts and tested backups are release-blocking controls.
