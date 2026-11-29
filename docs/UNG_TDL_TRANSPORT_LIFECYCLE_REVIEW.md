# UNG-TDL Deep Review: NEXUS, LAGRANGE, PULSAR and EDGE Delivery

**Audit date:** 2026-11-28  
**Branch:** `feature/ung-tdl-audit-baseline`  
**Status:** Source-level review of selected implementation and entrypoint files. No tests executed and no production services contacted.

## Executive summary

The existing transport foundation is reusable, but the reviewed source exposes several reliability and security-hardening priorities. The most important is that the PULSAR durable queue has a general-purpose enqueue API, while the inspected background delivery worker only processes `MACHINE-MIND` targets. The review did not find a general target dispatcher in the inspected PULSAR entrypoints.

This does not prove that other separately deployed workers do not exist. It does mean that arbitrary fan-out delivery must not be considered operationally complete based solely on the reviewed source.

## 1. Component findings

### NEXUS

Reviewed:
- `app.py`
- `interop.py`
- `pulsar_transport.py`
- `lagrange_transport.py`
- `lagrange_entrypoint.py`
- selected transport and interoperability tests

Observed:
- JANUS bearer introspection is used for message permissions.
- NEXUS persists inbound/outbound message records in PostgreSQL when configured.
- `message_id` is used as the primary key and duplicate message IDs are accepted as duplicates.
- Routing supports connector adapters, selected direct endpoint routes and PULSAR relay.
- The LAGRANGE transport signs requests with HMAC-SHA256 over method, path, timestamp, nonce and body hash.
- Delivery retries are bounded by a configurable attempt count in the NEXUS transport client.

Risks / questions:
- NEXUS routing performs synchronous delivery within the request path for the reviewed routes. A request may wait on downstream delivery and retries.
- A message record is inserted after the synchronous route attempt. A process crash after downstream acceptance but before the local insert can leave uncertain sender-side state; downstream idempotency is therefore essential.
- Connector adapter delivery returns early from the route branch; confirm whether those connector deliveries are recorded in the same audit/message ledger.
- Verify classification and schema-version validation are enforced beyond carrying metadata fields.
- Verify database transaction boundaries and unique-key race behavior under concurrent duplicate requests.

### LAGRANGE

Reviewed:
- `app/main.py`

Observed:
- The relay requires service identity, key ID, timestamp, nonce and HMAC signature.
- It rejects requests outside the configured clock-skew window.
- It validates that the signed service identity matches the envelope's `from` value.
- Destinations are resolved from an allow-listed service registry.
- It forwards to PULSAR's established NEXUS ingress path or a LAGRANGE inbound path for other destinations.

Critical hardening item:
- Replay nonce state is held in a process-local Python dictionary. It is not durable or shared across multiple workers/instances. A restart clears the cache, and separate instances do not share nonce history.

Recommended remediation:
- Use a shared atomic nonce store with TTL (for example PostgreSQL or Redis), keyed by service identity and nonce.
- Enforce uniqueness atomically; do not use a read-then-write race.
- Retain the timestamp window and key rotation support.
- Add tests for duplicate nonce across workers, restart behavior, concurrent requests and expired nonce cleanup.

Other questions:
- Relay forwarding is synchronous. Verify downstream timeout and response behavior for slow destinations.
- The relay validates the outer envelope but does not visibly persist a relay receipt or durable retry record itself. Durable responsibility must remain explicit at the sender or PULSAR boundary.
- Confirm TLS is enforced for every production destination URL and registry entry.

### PULSAR durable delivery

Reviewed:
- `app.py`
- `durable_delivery.py`
- `delivery_runtime.py`
- `acceptance_entrypoint.py`
- `server_entrypoint.py`
- `nexus_gateway.py`
- `machine_mind_delivery.py`
- `production_acceptance.py`

Observed:
- `DeliveryPlanner` supports idempotency checks, retry state and dead-letter transitions.
- SQLite delivery storage persists queue rows and dead-letter records.
- `/v1/nexus/inbound` authenticates the sender using JANUS introspection or a configured internal service token, then enqueues a delivery.
- The reviewed worker in `machine_mind_delivery.py` explicitly selects only `MACHINE-MIND` targets.
- The inspected entrypoints start that MACHINE-MIND worker.

Critical delivery coverage gap:
- The generic inbound route accepts arbitrary `target_system` values and enqueues them.
- The inspected background worker only dispatches rows whose target is `MACHINE-MIND`.
- No general-purpose destination dispatcher was found in the reviewed PULSAR entrypoints and worker files.
- Therefore, do not assume arbitrary queued targets are delivered just because `/v1/nexus/inbound` returns `accepted: true`. Acceptance currently means persisted/queued, not necessarily delivered.

Recommended remediation:
1. Add or confirm a generic allow-listed target dispatcher for all supported destinations.
2. Define one explicit owner for destination resolution (ATLAS registry or a controlled PULSAR service registry).
3. Use per-target service identity/credential policy; do not forward a broad shared bearer token to arbitrary destinations.
4. Implement lease/claim semantics so multiple worker replicas cannot deliver the same row concurrently.
5. Define max attempts, exponential backoff, jitter, timeout, terminal failure and DLQ policy per target.
6. Persist delivery receipts and expose queue, in-flight, delivered, retry and DLQ states.
7. Preserve idempotency keys across queue, retry, delivered and DLQ transitions.

Additional observation:
- `SQLiteDeliveryStore.seen()` checks the idempotency key in the active queue, but its DLQ lookup checks only the message ID. If a caller reuses an idempotency key with a new message ID after the original was dead-lettered, the current lookup may not recognize the prior idempotency key from the DLQ record. Add a durable idempotency index/tombstone across all terminal states.

### EDGE offline synchronization

Reviewed:
- `app.py`
- `atlas_client.py`

Observed:
- Events are persisted locally in SQLite before synchronization.
- Queue rows retain attempts, last error, delivered timestamp and receipt.
- Sync posts to NEXUS when configured, otherwise to the PULSAR ingress.
- A successful accepted response marks the row delivered.
- Failed sends increment attempts and preserve the queue row.
- The worker processes a limited batch and orders by ascending numeric priority, then creation time.

Hardening items:
- No maximum attempt count or backoff is visible in the reviewed EDGE sync loop; repeated failures are retried on each worker interval.
- Define whether lower numeric priority means more urgent; this differs from the PULSAR queue's descending priority ordering.
- Add lease/claim protection if more than one sync worker/process may operate on the same database.
- Bound queue growth and define disk-pressure behavior, retention and operator alerts.
- Define receipt verification and idempotency behavior for cases where downstream accepts a message but the response is lost.
- Ensure the node token is a scoped JANUS service credential and is rotated/revoked through IAM.

## 2. Prioritized remediation register

| ID | Finding | Severity | Owner candidate | Acceptance evidence |
|---|---|---|---|---|
| REL-01 | PULSAR generic queue has no general dispatcher in reviewed worker path | Critical | PULSAR | Integration test delivers to two non-MACHINE-MIND targets |
| REL-02 | LAGRANGE replay nonce cache is process-local | High | LAGRANGE | Shared atomic nonce test across instances and restart |
| REL-03 | PULSAR DLQ idempotency lookup omits stored idempotency key | High | PULSAR | Re-enqueue with same key/new ID rejected after DLQ |
| REL-04 | EDGE retries lack visible backoff/max-attempt policy | High | EDGE | Failure simulation proves bounded retries and recovery |
| REL-05 | EDGE and PULSAR priority ordering semantics differ | Medium | EDGE/PULSAR | Shared priority contract and ordering tests |
| REL-06 | PULSAR enqueue acceptance may be mistaken for final delivery | High | PULSAR/NEXUS | API response/status docs distinguish queued from delivered |
| REL-07 | NEXUS synchronous delivery and sender-side crash window | High | NEXUS | Failure-injection test and durable sender state |
| REL-08 | NEXUS connector branch audit/ledger coverage unclear | Medium | NEXUS | Connector delivery appears in audit and status API |
| REL-09 | Destination authorization and TLS policy require end-to-end verification | Critical | LAGRANGE/PULSAR | Allow-list, per-service auth and HTTPS policy tests |
| REL-10 | EDGE queue growth and disk-pressure policy undefined in reviewed loop | Medium | EDGE | Capacity, retention and low-disk tests |

## 3. Recommended acceptance test suite

Before wider UNG-TDL integration, require automated tests for:

1. Valid signed LAGRANGE request accepted once.
2. Replayed nonce rejected across distinct application instances.
3. Restart does not reopen the replay window for a still-valid nonce.
4. Unknown source, unknown key ID and unregistered destination rejected.
5. PULSAR inbound returns queued status and a queryable receipt.
6. Every supported non-MACHINE-MIND target is actually dispatched by an enabled worker.
7. Transient downstream failure retries with bounded exponential backoff.
8. Permanent downstream failure reaches DLQ.
9. Duplicate idempotency key is rejected after queued, delivered and DLQ states.
10. Worker crash after downstream acceptance does not cause duplicate side effects at the consumer.
11. EDGE outage preserves events locally and later synchronizes them.
12. Lost response after consumer acceptance is safely retried using stable message identity.
13. Queue growth, disk exhaustion and worker concurrency have deterministic behavior.
14. Unauthorized service identity and insufficient JANUS permissions are rejected.
15. All delivery state transitions are observable and traceable by message ID, correlation ID and trace ID.

## 4. Implementation sequence

1. Confirm deployed PULSAR entrypoint and worker topology.
2. Close generic PULSAR dispatcher coverage gap.
3. Fix idempotency retention across DLQ.
4. Move LAGRANGE nonce replay protection to a shared atomic store.
5. Standardize priority and retry semantics between EDGE and PULSAR.
6. Add end-to-end delivery receipt/status contracts.
7. Add failure-injection and multi-instance acceptance tests.
8. Only then onboard additional domain producers to the TDL event contract.

## 5. Scope and limitations

This is a source-level review of selected files on the default `main` branches, with the integration inventory stored separately on `feature/ung-tdl-audit-baseline`. It is not a deployment audit. The exact Railway start commands, environment variables, database persistence volumes, worker replica counts, external service registry values and runtime health have not been verified. The findings should be reconciled with deployed configuration before changing production systems.

**Conclusion:** The existing UNG transport foundation is worth retaining, but TDL must not treat queue acceptance as delivery completion. General destination dispatch, durable replay protection, end-to-end idempotency and explicit delivery receipts are the key reliability gates.
