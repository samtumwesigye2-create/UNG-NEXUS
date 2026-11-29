# UNG-TDL Final Architecture & Implementation Roadmap

**Audit date:** 2026-11-28  
**Branch:** `feature/ung-tdl-audit-baseline`  
**Milestone:** 8 of 8  
**Status:** Consolidated target architecture and prioritized implementation baseline. Not a production deployment approval.

## 1. Executive decision

UNG-TDL should be implemented as a governed event exchange and interoperability capability around existing UNG systems. It must not create a second identity authority, message broker, radio-control platform, network stack, edge queue, or domain application.

The target operating model is:

- **JANUS / UNG-IAM:** identity, service principals, permissions and revocation.
- **NEXUS:** integration authority, canonical ingress, schema validation, policy enforcement, routing and receipts.
- **LAGRANGE:** authenticated service-to-service relay.
- **PULSAR / Data-relay-server-:** durable delivery, retries, idempotency, fan-out and DLQ.
- **ATLAS:** service/node registry, capabilities and health; durability and authorization must be remediated/verified.
- **EDGE:** offline event capture and synchronization.
- **SENTINEL:** security monitoring, incidents and audit evidence.
- **VAULT:** protected evidence and governed storage.
- **Domain systems:** authoritative producers/consumers for their own business and operational facts.

## 2. Consolidated target architecture

```text
        JANUS identity / permissions
                    |
                    v
Domain services ----+---- EDGE offline producers
(DRACO, HORUS,      |     (durable local event store)
 CONSTELLATION,     |
 HERMES, WAVE,      v
 MESH, others)  Producer adapter
                    |
                    v
       UNG-NEXUS integration gateway
       - authenticate/bind principal
       - validate schema/version
       - authorize audience/purpose
       - enforce classification/retention
       - assign IDs/correlation/trace
       - durable ingress/outbox receipt
                    |
                    v
       UNG-LAGRANGE authenticated relay
                    |
                    v
       UNG-PULSAR durable delivery
       - per-target queues/dispatch
       - idempotency ledger
       - bounded retry/backoff
       - receipts and DLQ
                    |
          +---------+----------+
          |                    |
          v                    v
 Authorized consumers    SENTINEL audit/security
 (domain systems)        and VAULT evidence
          |
          v
 Consumer processing acknowledgement

 ATLAS supplies authorized service/capability discovery.
 WAVE owns network access; HERMES owns physical radio control.
 Neither is replaced or commandeered by TDL.
```

## 3. Non-negotiable architecture principles

1. One identity authority: JANUS.
2. One integration authority: NEXUS.
3. Reuse the established relay and durable delivery path: LAGRANGE and PULSAR.
4. Preserve domain ownership and authoritative domain databases.
5. Use a canonical, versioned, CloudEvents-compatible event contract with non-breaking adapters.
6. Enforce authorization and classification at ingress and consumer access; payload fields alone are not authority.
7. Treat delivery as at-least-once; require idempotent consumers and durable deduplication.
8. Distinguish received, validated, queued, delivered and processed states.
9. Preserve provenance, correlation, causation, trace and event time across every hop.
10. Make edge operation offline-first without allowing silent data loss.
11. Fail closed when identity or policy cannot be verified for protected data.
12. Make replay, redrive, administrative actions and policy decisions auditable.
13. No production-readiness claims without deployment, security, performance and recovery evidence.

## 4. Consolidated source-level findings

### Critical / P0
- LAGRANGE replay defense is process-local in inspected source; not replica-safe and lost on restart.
- NEXUS LAGRANGE adapter replay cache is also in-memory.
- PULSAR DLQ lookup does not deduplicate by idempotency key across terminal state.
- Reviewed PULSAR worker wiring is MACHINE-MIND-specific; generic target dispatch is not established.
- NEXUS synchronous route followed by persistence has a crash window requiring durable outbox/receipt semantics.
- ATLAS capability registry and some control-plane state are in-memory; visible authorization gaps were identified in the prior identity/governance audit.
- Production persistence, backup, replica topology and actual deployed workers remain unverified.

### High / P1
- EDGE and PULSAR retry/priority/expiry semantics are inconsistent.
- Consumer business-processing acknowledgement is not consistently distinguished from transport acceptance.
- Classification, policy version, purpose, audience and provenance are not consistently carried through all reviewed envelope models.
- JANUS audit error handling and permission/service credential lifecycle need hardening.
- SENTINEL actor attribution and shared static-secret integration need stronger authoritative identity and key-rotation controls.
- VAULT clearance/approver context requires explicit authoritative grant validation.
- AEGIS, ORION, NEMESIS and APOLLO interfaces require deeper ownership/contract review.

## 5. Implementation phases and exit gates

### Phase 0 — Governance and design freeze
Deliverables:
- approve canonical event schema and taxonomy;
- name owners for JANUS, NEXUS, LAGRANGE, PULSAR, ATLAS, EDGE and domain adapters;
- approve classification, purpose, audience and retention matrix;
- approve SLO/RPO/RTO targets from operational requirements;
- define change control and security review.

Exit: signed schema/policy/ownership decisions and versioned contract fixtures.

### Phase 1 — Critical transport and control-plane remediation
Work:
- shared atomic replay/nonce store for LAGRANGE and adapters;
- PULSAR idempotency ledger covering active, delivered, failed and DLQ states;
- generic allow-listed PULSAR dispatcher with per-target receipts;
- NEXUS transactional outbox and crash-safe durable acceptance;
- ATLAS durable registry, authenticated control-plane routes and authoritative actor attribution;
- deployment persistence and backup verification.

Exit: P0 restart, concurrency, crash-window, DLQ and generic dispatch tests pass.

### Phase 2 — Canonical schema and policy enforcement
Work:
- canonical CloudEvents-compatible TDL schema and registry;
- NEXUS versioned adapter preserving legacy NexusEnvelope;
- complete metadata propagation through LAGRANGE and PULSAR;
- JANUS principal binding, audience authorization and permission map;
- classification/purpose/policy enforcement;
- signature key IDs and rotation.

Exit: compatibility, authorization, integrity and data leakage tests pass.

### Phase 3 — Domain adapters and edge synchronization
Work:
- EDGE adapter with durable sequence, offline queue and synchronization receipts;
- pilot one domain producer/consumer pair (DRACO or HORUS);
- add CONSTELLATION, MESH, WAVE and HERMES event adapters within their domain boundaries;
- audit SENTINEL and VAULT integration;
- review AEGIS, ORION, NEMESIS and APOLLO interfaces before committing their adapter scope.

Exit: per-domain contracts, owner approval, provenance and end-to-end delivery/processing acknowledgement pass.

### Phase 4 — Operational readiness
Work:
- metrics, dashboards and alert thresholds;
- capacity/load and backpressure testing;
- multi-replica and provider outage testing;
- backup/restore and disaster recovery exercises;
- operational runbooks, escalation and incident response;
- staged rollout, shadow comparison, rollback and retirement of legacy paths.

Exit: measured SLO/RPO/RTO evidence, security sign-off, restore report and production change approval.

## 6. Priority backlog

| ID | Priority | Work item | Owner | Dependency / exit evidence |
|---|---|---|---|---|
| TDL-001 | P0 | Shared replay store and atomic nonce uniqueness | LAGRANGE/NEXUS | Multi-replica + restart tests |
| TDL-002 | P0 | PULSAR generic allow-listed dispatcher | PULSAR/NEXUS | Per-target delivery receipts |
| TDL-003 | P0 | DLQ-wide idempotency tombstone/index | PULSAR | Same-key/new-ID collision tests |
| TDL-004 | P0 | NEXUS durable outbox and acceptance receipts | NEXUS | Crash-window test |
| TDL-005 | P0 | ATLAS durable registry and protected control plane | ATLAS/JANUS | Persistence/auth/restart tests |
| TDL-006 | P0 | Production storage/backup/restore verification | Platform owners | Restore report |
| TDL-007 | P1 | Canonical schema registry and adapters | NEXUS/domain owners | Round-trip compatibility suite |
| TDL-008 | P1 | End-to-end classification/purpose/audience policy | JANUS/NEXUS/governance | Negative authorization suite |
| TDL-009 | P1 | Shared retry/priority/expiry semantics | EDGE/PULSAR | Queue conformance suite |
| TDL-010 | P1 | Consumer inbox/outbox and business acknowledgement | Domain owners | Crash/replay tests |
| TDL-011 | P1 | SENTINEL authoritative actor and audit metadata | SENTINEL/JANUS | Audit integrity tests |
| TDL-012 | P1 | VAULT approval/clearance grant validation | VAULT/JANUS | Negative approval/access tests |
| TDL-013 | P1 | Domain adapter pilot and rollout | NEXUS/domain owners | End-to-end pilot evidence |
| TDL-014 | P2 | Observability dashboards and SLO reporting | Platform operations | Alert/operational acceptance |
| TDL-015 | P2 | AEGIS/ORION/NEMESIS/APOLLO interface completion | Respective owners | Reviewed contracts |

## 7. Rollout strategy

1. Build and test in isolated CI/staging only.
2. Start with one producer and one consumer using synthetic/non-sensitive events.
3. Run adapter in shadow mode beside existing route; compare IDs, payload hashes, policy decisions and receipts.
4. Enable one-way canary for an approved audience.
5. Expand by domain and consumer only after exit gates.
6. Keep rollback to the existing route until new route demonstrates stable durable delivery and audit.
7. Retire old routes only with owner approval and evidence that no consumers remain.

Do not migrate all producers at once.

## 8. Operational governance

- Architecture owner: NEXUS integration authority.
- Identity owner: JANUS/IAM.
- Transport owners: LAGRANGE and PULSAR.
- Registry owner: ATLAS.
- Edge owner: EDGE.
- Domain owners: each producer/consumer system.
- Security/audit owner: SENTINEL with JANUS identity binding.
- Protected evidence owner: VAULT.
- Data governance owner: designated policy authority for classification, purpose, audience and retention.

All production changes require reviewed code, CI evidence, deployment configuration review, rollback plan and named operational owner.

## 9. Final readiness statement

The eight-milestone source audit and architecture design baseline is complete. It establishes the target topology, contracts, major source-level gaps, remediation order, testing strategy and rollout gates.

It does **not** establish that UNG-TDL is implemented, deployed, production-connected, secure in runtime, or production-ready. Those claims require completion of the P0/P1 backlog, execution of the test plan, review of real deployment configuration, and successful operational recovery exercises.

**Final architecture decision:** extend the existing UNG ecosystem through NEXUS, JANUS, LAGRANGE, PULSAR, ATLAS, EDGE, SENTINEL and VAULT; preserve domain ownership; implement the canonical event contract additively; and promote only through evidence-based release gates.
