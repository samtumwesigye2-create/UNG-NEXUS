# UNG-TDL Repository Audit & Integration Inventory

**Audit date:** 2026-11-28  
**Branch:** `feature/ung-tdl-audit-baseline`  
**Scope:** Initial source-level discovery of repositories accessible to the connected GitHub account  
**Status:** Preliminary audit; no runtime deployments, live service health, secrets, or production data were inspected.

## 1. Executive finding

UNG already contains substantial building blocks for the proposed UNG-TDL capability. The recommended implementation is an additive integration layer around the existing NEXUS → LAGRANGE → PULSAR path, with JANUS/IAM retaining identity authority and ATLAS retaining service/node registry responsibilities.

Do not create a second message broker, relay, identity authority, or radio-control platform.

The current audit is source-level. Repository presence and code inspection do not prove that a service is deployed, healthy, correctly configured, or operational in production.

## 2. Confirmed repository inventory

| Repository | Observed source-level capability | UNG-TDL disposition |
|---|---|---|
| [UNG-CORE](https://github.com/samtumwesigye2-create/UNG-CORE) | Service bootstrap conventions, IAM boundary, audit/event ledger contract, health/readiness, Data Relay publishing contract | Reuse conventions and audit boundary |
| [UNG-NEXUS](https://github.com/samtumwesigye2-create/UNG-NEXUS) | FastAPI integration gateway, endpoint registry, connector registry, message routing, message persistence, JANUS introspection | Primary integration owner; extend |
| [UNG-LAGRANGE](https://github.com/samtumwesigye2-create/UNG-LAGRANGE) | Authenticated service relay, destination lookup, delivery correlation, HMAC request signing and replay checks | Reuse transport |
| [Data-relay-server-](https://github.com/samtumwesigye2-create/Data-relay-server-) | PULSAR delivery primitives, durable queue adapter, idempotency, retry scheduling, dead-letter queue and fan-out planning | Reuse durable delivery; verify deployed role and adapter wiring |
| [UNG-IAM](https://github.com/samtumwesigye2-create/UNG-IAM) | Independent identity authority, service identities, permissions, token introspection and credential revocation | Preserve as JANUS/IAM authority; no duplicate IAM |
| [UNG-ATLAS](https://github.com/samtumwesigye2-create/UNG-ATLAS) | Capability registry, service discovery, health probes, edge heartbeat and telemetry interfaces | Extend existing registry contracts |
| [UNG-EDGE](https://github.com/samtumwesigye2-create/UNG-EDGE) | Physical edge runtime, SQLite event store, offline outbound queue, retry/sync worker, NEXUS/PULSAR hooks and ATLAS heartbeat client | Reuse edge runtime |
| [UNG-WAVE-](https://github.com/samtumwesigye2-create/UNG-WAVE-) | UGANET/LINK256 wireless access gateway, WAN selection, Wi-Fi, cellular, Ethernet and edge networking | Integrate at network boundary; not a replacement message broker |
| [UNG-HERMES](https://github.com/samtumwesigye2-create/UNG-HERMES) | VHF/UHF physical-radio control abstraction, Hamlib/rigctld, radio status and PULSAR event hooks | Preserve radio ownership; integrate events only |
| [UNG-HORUS](https://github.com/samtumwesigye2-create/UNG-HORUS) | Orbital calculations, TLE, positions, passes, Doppler and PULSAR publication | Integrate as a domain producer |
| [UNG-DRACO](https://github.com/samtumwesigye2-create/UNG-DRACO) | Observation ingestion, correlation, fusion, tracking, alerts and NEXUS transport | Integrate as observation producer; preserve provenance |
| [UNG-CONSTELLATION](https://github.com/samtumwesigye2-create/UNG-CONSTELLATION) | Satellite/remote-sensor operations, sensor hub, NEXUS/PULSAR forwarding and edge integrations | Integrate as sensor producer |
| [UNG-MESH](https://github.com/samtumwesigye2-create/UNG-MESH) | Common operating picture, aircraft/boat/field-asset reports and sensor ingestion | Integrate through controlled data interfaces; distinguish live and simulated data |
| [-UNG-SENTINEL](https://github.com/samtumwesigye2-create/-UNG-SENTINEL) | Security alerts, incidents, operational audit events, JANUS bearer authorization and signed ingest/replay checks | Reuse security monitoring |
| [UNG-VAULT](https://github.com/samtumwesigye2-create/UNG-VAULT) | Encrypted storage, key-wrapping backends, JANUS introspection, clearance/compartment checks and tamper-evident audit | Reuse protected storage and audit capabilities |
| [UNG-AEGIS](https://github.com/samtumwesigye2-create/UNG-AEGIS) | Application and deployment entry points identified; detailed interface review outstanding | Audit next |
| [UNG-ORION](https://github.com/samtumwesigye2-create/UNG-ORION) | Application, JANUS gate and intelligence-fusion directories identified | Audit next |
| [UNG-NEMESIS](https://github.com/samtumwesigye2-create/UNG-NEMESIS) | Business continuity/recovery architecture, authentication and integration modules identified | Audit next |
| [UNG-APOLLO](https://github.com/samtumwesigye2-create/UNG-APOLLO) | Existing NEXUS acceptance probe and integration route reference | Verify interface and ownership |
| [UNG-IAM permissions](https://github.com/samtumwesigye2-create/UNG-IAM/blob/main/ecosystem_permissions.py) | Existing permissions include NEXUS message read/write, endpoint management, ATLAS registry, and EDGE event/telemetry capabilities | Extend only through controlled IAM change process |

## 3. Existing integration path

The inspected NEXUS source implements the preferred relay sequence:

`UNG producer → UNG-NEXUS → UNG-LAGRANGE → UNG-PULSAR`

NEXUS also contains a compatibility path for direct PULSAR delivery when LAGRANGE is not configured, and endpoint-based delivery for selected destinations.

Relevant existing NEXUS files:
- `interop.py`: `NexusEnvelope` and connector registry.
- `app.py`: endpoint registry, message routes, JANUS token introspection, message persistence and routing.
- `pulsar_transport.py`: LAGRANGE-preferred PULSAR relay with compatibility fallback.
- `lagrange_transport.py`: signed LAGRANGE request construction and retry handling.
- `test_interop.py` and `test_lagrange_transport.py`: existing envelope, connector and transport contract tests.

LAGRANGE exposes `/v1/relay` and implements service authentication using signed requests, timestamps and nonces with replay checks.

PULSAR's `durable_delivery.py` defines idempotency, retry scheduling, dead-letter handling and fan-out planning. `delivery_runtime.py` provides a SQLite-backed delivery store. Verify the deployed entrypoint and durable backend configuration before assuming these primitives are active in every environment.

## 4. Important compatibility observations

### 4.1 Existing envelope versus proposed CloudEvents envelope

NEXUS currently uses a custom `NexusEnvelope` with fields including:
- `source_system`
- `target_system`
- `message_type`
- `payload`
- `message_id`
- `correlation_id`
- `trace_id`
- `schema_version`
- `priority`
- `classification`
- `sent_at`

The proposed TDL canonical contract uses CloudEvents-compatible fields such as `specversion`, `id`, `source`, `type`, `time`, `dataschema` and `data`.

**Decision:** Do not replace the existing NEXUS envelope in-place. Implement a versioned adapter and mapping contract so existing producers and consumers continue to work during migration.

### 4.2 Authentication differs by service boundary

The inspected repositories include JANUS bearer-token introspection, service-token patterns, API-key-protected interfaces and LAGRANGE signed service requests.

**Decision:** Preserve each system's current security boundary during discovery. Define a consistent TDL identity contract through JANUS and service-to-service credentials, then migrate integrations in controlled, tested steps. Do not introduce a shared static secret as a universal identity mechanism.

### 4.3 Registry persistence requires verification

ATLAS exposes capability/service registration and edge heartbeat interfaces. The inspected capability registry and edge-node heartbeat implementation use process-local in-memory structures.

**Decision:** Verify the deployed registry persistence model, restart behavior and multi-replica behavior. Do not treat the inspected in-memory collections as durable inventory until verified.

### 4.4 Edge delivery already exists

UNG-EDGE documents a local SQLite event store, offline-first queue, retry/sync worker and NEXUS/PULSAR relay hooks.

**Decision:** Reuse and contract-test this edge delivery implementation. Do not create a competing TDL edge queue.

### 4.5 Domain ownership must remain intact

- WAVE owns the UGANET/LINK256 wireless access and WAN networking boundary.
- HERMES owns configured physical-radio control.
- HORUS owns orbital calculations and pass geometry.
- DRACO owns its observation, correlation, fusion and tracking domain.
- CONSTELLATION owns its satellite and remote-sensor domain.
- MESH owns its common operating picture and sensor-feed application.
- TDL standardizes authorized exchange; it does not absorb these domain services.

## 5. Initial gap register

| ID | Gap / question | Priority | Required evidence |
|---|---|---|---|
| AUD-01 | Canonical schema and version compatibility across producers | Critical | Representative event payloads and tests |
| AUD-02 | NEXUS message persistence, delivery state and retry boundaries | Critical | Full route review and integration tests |
| AUD-03 | PULSAR durable backend and active deployment entrypoint | Critical | Deployment configuration and runtime verification |
| AUD-04 | ATLAS registry durability and multi-replica behavior | High | Storage implementation and restart tests |
| AUD-05 | JANUS service identity and permission consistency | Critical | IAM permission map and service integration tests |
| AUD-06 | Edge queue acknowledgement, ordering and recovery guarantees | High | EDGE sync implementation and failure tests |
| AUD-07 | Cross-system provenance, timestamp and freshness semantics | High | Producer schema review |
| AUD-08 | SENTINEL audit coverage for TDL administrative and security actions | High | Event contract and end-to-end tests |
| AUD-09 | CONSTELLATION/MESH live versus simulated source labeling | High | Payload contract and consumer behavior |
| AUD-10 | AEGIS, ORION, NEMESIS and remaining system interface ownership | Medium | Follow-up repository audit |
| AUD-11 | Operational health and observability consistency | Medium | Health/readiness and telemetry inventory |
| AUD-12 | Retention, classification and tenant-isolation policy mapping | Critical | Approved data governance matrix |

## 6. Recommended implementation boundary

Keep NEXUS as the integration authority and add a TDL compatibility layer in stages:

1. Define versioned TDL event schemas and compatibility tests.
2. Add a non-breaking NEXUS envelope adapter.
3. Reuse LAGRANGE for authenticated internal relay.
4. Reuse PULSAR for durable delivery, retries and dead-letter handling.
5. Reuse JANUS for identities and permissions.
6. Reuse ATLAS for node and capability registration after durability verification.
7. Reuse EDGE for offline queueing and synchronization.
8. Integrate domain producers through documented adapters.
9. Publish normalized event metadata and provenance to authorized consumers.
10. Add common observability and acceptance tests.

No new independent IAM, broker, radio-control system or edge queue is authorized by this baseline.

## 7. Follow-up audit sequence

**Next repository reviews:**
1. Complete NEXUS, LAGRANGE and PULSAR delivery lifecycle and persistence review.
2. Complete JANUS permissions and service-credential review without changing its protected repository.
3. Verify ATLAS persistence and EDGE synchronization.
4. Review AEGIS, ORION, NEMESIS, APOLLO and remaining system interfaces.
5. Produce a final dependency matrix, schema mapping and implementation backlog.

## 8. Audit limitations

This document records source-level evidence from repository roots, selected README files, implementation modules and tests. It does not claim:
- that every repository was exhaustively inspected;
- that tests were executed;
- that production endpoints were contacted;
- that deployment secrets or runtime variables were verified;
- that services are currently healthy;
- that source-level behavior exactly matches deployed behavior.

All production-readiness claims require separate deployment and runtime verification.

**Baseline conclusion:** UNG-TDL should be delivered as a compatibility, schema-governance and shared-data layer around existing UNG infrastructure. NEXUS remains the integration owner; LAGRANGE and PULSAR remain the relay and durable-delivery path; JANUS remains the identity authority; existing domain services retain their ownership.
