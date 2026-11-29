# UNG-TDL End-to-End Security & Integration Test Plan

**Audit date:** 2026-11-28  
**Branch:** `feature/ung-tdl-audit-baseline`  
**Milestone:** 7 of 8  
**Status:** Test strategy and source-level test inventory. This document does not claim tests were executed.

## 1. Executive result

Existing repositories contain useful unit and service-level tests, but the reviewed evidence does not establish a single end-to-end TDL conformance suite spanning JANUS → NEXUS → LAGRANGE → PULSAR → domain consumer → SENTINEL/VAULT audit/evidence.

The release gate must be based on cross-repository tests using shared fixtures and isolated services. Existing tests should be retained and extended rather than replaced.

## 2. Existing test evidence reviewed

| Repository | Test evidence observed | Coverage visible in inspected files | Important gap |
|---|---|---|---|
| UNG-NEXUS | `test_interop.py`, `test_lagrange_transport.py`, `test_lagrange_inbound.py`; GitHub Actions CI | NexusEnvelope serialization, connector discovery, HMAC request construction, LAGRANGE preference | No full event governance round-trip or consumer business acknowledgement demonstrated |
| UNG-LAGRANGE | `tests/test_relay.py`; CI/workflow inventory | Missing auth, bad signature, nonce replay, destination routing | Replay test uses process-local nonce state; no restart/multi-replica replay test |
| PULSAR | `test_durable_delivery.py`, `test_production_acceptance.py`; CI | Planner idempotency, fan-out, retry-to-DLQ, MACHINE-MIND acceptance enqueue | No observed integration test proving generic delivery for arbitrary authorized targets; DLQ idempotency collision not covered |
| EDGE | `pi_stack_transaction_test.py` | Physical-stack health, edge event record, core publish and oracle transaction against local endpoints | Script is environment-dependent and is not a portable isolated queue/relay conformance suite |
| JANUS, ATLAS, SENTINEL, VAULT | Existing tests/interfaces identified in earlier audit | Identity, registry, signed ingest, audit and protected storage primitives | Unified policy and TDL event integration tests remain required |

The test inventory is based on selected source files and workflow definitions, not a complete repository-wide test execution.

## 3. Test environments and safety

Create isolated CI services or disposable containers for:
- JANUS test identity authority and short-lived service principals;
- NEXUS API and test database;
- LAGRANGE with shared replay store;
- PULSAR durable queue, dispatcher and DLQ;
- ATLAS test registry;
- one representative domain producer and consumer;
- SENTINEL audit receiver and VAULT test backend.

Use synthetic fixtures only. Never use production secrets, real operational telemetry, or live radio/sensor control endpoints. Do not direct integration tests to production services. Tests must not trigger physical actuation.

## 4. End-to-end test journeys

### E2E-01 — authorized event
A valid JANUS service principal publishes a schema-valid event through NEXUS. NEXUS binds authoritative producer identity, validates policy/audience/classification, queues through LAGRANGE/PULSAR, and the authorized consumer acknowledges processing. Assert one business effect and complete correlated receipts.

### E2E-02 — authentication and authorization denial
Test missing, expired, revoked and wrong-audience credentials; unauthorized event type, target and purpose; invalid classification; policy engine unavailable. Assert denial before protected delivery and an auditable reason code.

### E2E-03 — schema compatibility
Test supported old/new minor versions, unknown optional fields, unsupported major versions, missing required fields, invalid type/unit and payload size limit. Assert no silent coercion or loss of governance metadata.

### E2E-04 — tampering and signature
Modify body after signing, change key ID, use revoked/unknown key, replay signed body, and test key rotation overlap. Assert integrity failures are quarantined and never treated as transient delivery failures.

### E2E-05 — duplicate and retry
Submit same event concurrently and sequentially through two NEXUS instances; retry after timeout and after destination accepted but caller timed out. Assert stable ID, one business effect, and reconciled delivery state.

### E2E-06 — generic dispatch and fan-out
Deliver to two allow-listed domain consumers, one unknown destination and one disabled destination. Assert each authorized target receives exactly the intended event, unauthorized/unknown destinations fail closed, and receipts are per target.

### E2E-07 — outage and recovery
Stop PULSAR destination, restart LAGRANGE, stop JANUS, stale ATLAS registry, disconnect EDGE, fill queue volume in isolated test. Assert bounded retry, explicit unknown outcome, no false acceptance, backpressure, and eventual reconciliation.

### E2E-08 — DLQ and redrive
Force permanent failure, verify DLQ metadata, attempt same logical idempotency key with a new message ID, then perform authorized redrive. Assert deduplication, preserved event ID, reason, actor and audit receipt.

### E2E-09 — classification and data leakage
Attempt classification downgrade, unauthorized audience, log injection, secret/token in payload and sensitive data in error. Assert policy rejection/redaction and absence of credentials or restricted payload in logs.

### E2E-10 — edge offline synchronization
Create offline events with local sequence, restart edge service, reconnect with duplicates and out-of-order delivery. Assert durable local data, sequence-gap reporting, stable IDs and idempotent cloud processing.

### E2E-11 — audit/evidence integrity
Verify SENTINEL audit record has authenticated actor, policy decision, event ID, trace/correlation, timestamp and outcome. Verify VAULT evidence reference/hash and access decision are independently validated.

### E2E-12 — disaster restore
Restore NEXUS/PULSAR/ATLAS data and keys into an isolated environment. Verify queue/DLQ/idempotency state, event signatures, authorization, and no duplicate business effects after controlled replay.

## 5. Security test matrix

| Control | Positive test | Negative/adversarial test | Required evidence |
|---|---|---|---|
| JANUS principal | valid scoped service principal | expired/revoked/wrong scope | principal ID + decision record |
| Service transport | valid mTLS/HMAC per approved boundary | invalid cert/signature/key | handshake/signature result |
| Replay defense | unique nonce accepted | same nonce concurrent, restart, cross-replica | shared atomic store evidence |
| Authorization | allowed action and audience | spoofed actor, unauthorized target | policy decision + denial |
| Classification | authorized label preserved | downgrade, invalid label | validated policy result |
| Integrity | valid signature/hash | payload mutation and wrong key | verification outcome |
| Idempotency | retry same logical operation | new message ID/same key after DLQ | durable dedupe record |
| Audit | verified actor and action | caller-supplied actor spoofing | SENTINEL audit event |
| Protected evidence | authorized read/write | self-approval, missing compartment | VAULT decision record |
| Data minimization | safe event/log fields | token/secret injection | automated secret scan |

## 6. Required contract test artifacts

Maintain version-controlled fixtures:
- canonical valid event for every supported schema;
- old-version and additive-field compatibility examples;
- malformed and oversized payloads;
- classification/purpose/audience policy cases;
- valid/invalid signature vectors;
- duplicate/replay/idempotency collision cases;
- delivery receipt and consumer acknowledgement examples;
- DLQ and redrive examples;
- edge offline sequence fixtures.

Each fixture must identify schema version, expected validation result, expected policy result and expected state transition.

## 7. CI/CD integration

- Keep per-repository unit tests and static checks.
- Add shared schema/contract tests as a versioned dependency or shared fixture package.
- Add NEXUS/LAGRANGE/PULSAR integration workflow on pull requests.
- Run full domain integration suite nightly and before release.
- Run fault-injection and disaster recovery tests in isolated staging on a controlled cadence.
- Publish test reports, coverage, build SHA, container versions and fixture version.
- Protect release promotion on P0 security/reliability tests.
- Do not let skipped integration tests be reported as passed.

Existing reviewed workflows run local pytest/compile checks in NEXUS and PULSAR. No cross-repository end-to-end workflow was observed in the inspected workflow files.

## 8. Release acceptance gates

A release candidate is blocked unless:
1. all critical schema and compatibility tests pass;
2. JANUS identity and authorization fail closed;
3. replay protection passes restart and multi-replica concurrency tests;
4. PULSAR generic dispatch is proven for every declared supported destination;
5. idempotency spans active queue, retries, delivered state and DLQ;
6. NEXUS crash-window test proves stable reconciliation;
7. classification and data leakage tests pass;
8. consumer business effects are idempotent;
9. audit/evidence integrity tests pass;
10. backup restore and edge recovery pass;
11. deployment configuration and secrets are independently reviewed;
12. test evidence is tied to exact commit and image digests.

## 9. Severity and disposition

- **P0:** authentication/authorization bypass, replay acceptance, duplicate critical business effect, classification downgrade, lost acknowledged event, false delivery/processing receipt, missing generic delivery path.
- **P1:** unbounded retries, missing DLQ audit, stale registry authorization, incomplete trace/audit metadata, untested restore.
- **P2:** dashboard/reporting gaps, non-critical metadata consistency, optimization.

## 10. Execution status

This milestone records test design and selected existing test files/workflows. Tests were not executed in this audit session. No production service was contacted. A green CI status, staging run, security test report and disaster recovery result must be attached before claiming implementation readiness.

**Milestone 7 conclusion:** existing unit tests are a useful base, but release confidence requires a shared cross-repository conformance suite and explicit adversarial, outage, replay and recovery evidence.
