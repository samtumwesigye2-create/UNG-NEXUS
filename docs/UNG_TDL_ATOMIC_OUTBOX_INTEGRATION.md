# UNG-TDL Atomic Event-to-Outbox Integration

## Acceptance
- JANUS bearer authentication and an explicit nexus.events.write permission are required.
- producer_id must equal the stable authenticated JANUS principal ID.
- Every audience, classification, and purpose requires an explicit JANUS permission.
- Canonical CloudEvents and UNG governance metadata are validated before persistence.
- NEXUS_TDL_AUDIENCE_TARGETS_JSON must explicitly map every audience to a PULSAR target system ID. Missing or malformed mappings fail closed. No mapping is inferred.
- PULSAR transport credentials must be configured before accepting the event.

## Atomicity and fan-out
Within one PostgreSQL transaction, NEXUS inserts the canonical event ledger row and one deterministic outbox/message row per configured audience. The event ledger is unique on event ID and idempotency key. Per-audience message IDs are UUIDv5 values derived from event ID and audience. A collision where either key refers to a different event, payload, or producer returns 409. An exact duplicate creates no additional outbox rows.

The complete canonical event is retained as the envelope payload. The outbox worker submits asynchronously; HTTP 202 means durably queued, not delivered.

## Configuration
Example shape only: NEXUS_TDL_AUDIENCE_TARGETS_JSON={"ung-atlas":"UNG-ATLAS"}
Operators must supply approved real mappings and secrets through their deployment configuration manager. Existing DATABASE_URL, PULSAR_BASE_URL, and LAGRANGE/PULSAR transport credentials are also required.

## Boundaries
This is not a production deployment. No production credentials, mappings, databases, or endpoints are changed. Audience mapping governance and downstream consumer permissions require review before deployment.
