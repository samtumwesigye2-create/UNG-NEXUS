# UNG-TDL Event Schema & Interoperability Contract

**Audit date:** 2026-11-28  
**Branch:** `feature/ung-tdl-audit-baseline`  
**Milestone:** 4 of 8  
**Status:** Proposed canonical contract; source-level compatibility review, not an implementation release.

## 1. Decision

Adopt a versioned, CloudEvents-compatible TDL event contract at the NEXUS boundary. Preserve the existing NEXUS `NexusEnvelope`, LAGRANGE relay envelope, and PULSAR delivery record as transport-specific representations. Implement explicit adapters and contract tests; do not perform a flag-day replacement.

NEXUS remains the integration authority. LAGRANGE remains authenticated relay. PULSAR remains durable delivery. JANUS remains identity authority. Domain systems remain owners of their domain facts.

## 2. Canonical event envelope

The canonical event is an immutable business/operational fact or command with a stable identity and explicit provenance. CloudEvents-style context attributes are used for interoperability; UNG-specific governance attributes are carried in a namespaced extension object.

Required attributes:
- `specversion`: `1.0` (CloudEvents context version)
- `id`: globally unique event ID, stable across retries and replays
- `source`: stable producer URI/name, e.g. `urn:ung:draco`
- `type`: reverse-DNS-like domain event name, e.g. `org.ung.draco.observation.detected`
- `time`: RFC 3339 UTC event-occurrence time
- `datacontenttype`: normally `application/json`
- `dataschema`: immutable/versioned schema URI or registry identifier
- `data`: domain payload
- `ung`: governed extension object described below

Required `ung` fields:
- `schema_version`: semantic contract version, e.g. `1.0.0`
- `producer_id`: JANUS service-principal identifier, not a bearer token
- `producer_instance`: optional ATLAS node/service instance identifier
- `audience`: explicit intended consumer/system or approved topic
- `classification`: policy-controlled label from the approved UNG taxonomy
- `policy_version`: version of the governing data-sharing policy
- `purpose`: declared processing purpose
- `correlation_id`: workflow/request correlation
- `causation_id`: immediate parent event/command ID when applicable
- `traceparent`: W3C trace context when available
- `idempotency_key`: stable logical operation key where retries can create new transport attempts
- `integrity`: algorithm, key ID, signature or digest metadata when signing is enabled

Optional attributes: `subject`, `dataschema` description, `sequence`, `observed_at`, `expires_at`, `geospatial_reference`, `quality`, `provenance`, `extensions`.

Never put credentials, access tokens, passwords, private keys, session cookies, or raw secrets in the envelope or payload.

## 3. Illustrative JSON event

```json
{
  "specversion": "1.0",
  "id": "01JUNG8K4M6T9Y2P3Q7R5S1V0A",
  "source": "urn:ung:draco",
  "type": "org.ung.draco.observation.detected",
  "subject": "observation/obs-4821",
  "time": "2026-11-28T18:30:00Z",
  "datacontenttype": "application/json",
  "dataschema": "urn:ung:schema:draco.observation.detected:1.0.0",
  "ung": {
    "schema_version": "1.0.0",
    "producer_id": "janus:service:ung-draco",
    "producer_instance": "atlas:node:draco-east-01",
    "audience": ["ung-nexus"],
    "classification": "internal",
    "policy_version": "ung-data-policy:1",
    "purpose": "authorized_observation_fusion",
    "correlation_id": "corr-20261128-0042",
    "causation_id": null,
    "traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
    "idempotency_key": "draco:obs-4821:detected:v1",
    "integrity": {
      "algorithm": "HMAC-SHA256",
      "key_id": "draco-event-2026-01",
      "value": "BASE64_SIGNATURE_PLACEHOLDER"
    }
  },
  "data": {
    "observation_id": "obs-4821",
    "observed_at": "2026-11-28T18:29:58Z",
    "sensor_id": "sensor-17",
    "measurement": {
      "kind": "example",
      "value": 1
    },
    "provenance": {
      "method": "sensor_observation",
      "source_record": "local-record-4821"
    }
  }
}
```

This is an illustrative contract example, not a real observation or valid signature. Classification values and allowed purposes must be finalized by governance owners before production use.

## 4. Mapping to existing formats

| Canonical field | NEXUS `NexusEnvelope` | LAGRANGE adapter/relay | PULSAR delivery |
|---|---|---|---|
| Event ID | `message_id` | `message_id` / relay ID | `message_id` |
| Source | `source_system` | `source_system` or relay `from` | `source` |
| Target/audience | `target_system` | `target_system` / relay `to` | `targets` |
| Type | `message_type` | `message_type` | `event_type` |
| Payload | `payload` | `payload` | `payload` |
| Correlation | `correlation_id` | `correlation_id` / idempotency metadata | add explicit field |
| Trace | `trace_id` | `trace_id` | add explicit field |
| Schema | `schema_version` | `schema_version` | add explicit field |
| Classification | `classification` | not present in reviewed adapter model | add explicit field |
| Time | `sent_at` | relay timestamp is request-auth timestamp, not event time | delivery scheduling timestamp is not event time |

Important: do not conflate event occurrence time, producer send time, relay authentication timestamp, enqueue time, and consumer processing time. Store them as distinct fields/telemetry.

Current source observations:
- NEXUS `interop.py` defines a custom `NexusEnvelope` with source, target, message type, payload, IDs, schema version, priority, classification and sent time.
- NEXUS LAGRANGE adapter model currently accepts a narrower envelope and forbids extra fields.
- LAGRANGE relay validates a legacy `from`/`to` wrapper and forwards `payload` to the destination.
- PULSAR `Delivery` carries source, targets, event type, payload, message ID, idempotency key, priority and retry state, but not the full governance context.

Therefore, schema preservation must be deliberate: the adapter should carry the full canonical event as the payload and separately map transport routing metadata. Do not silently discard classification, policy, provenance, trace, or schema identifiers.

## 5. Versioning and compatibility

Use semantic versions for domain schemas:
- PATCH: clarification or optional additive field that does not change meaning.
- MINOR: backward-compatible optional field or new event type.
- MAJOR: breaking field/type/semantic change.

Rules:
1. Published schema versions are immutable.
2. Producers must declare schema version and validate before publish.
3. Consumers must reject unsupported major versions with a structured error; unknown optional fields should be tolerated where safe.
4. Breaking changes require a new major schema and a documented dual-read/dual-publish migration window.
5. No silent reinterpretation, renaming, unit conversion, or defaulting of missing security metadata.
6. Maintain a compatibility matrix for every producer-consumer pair.
7. Retain old schema validators for the full replay/retention window.

## 6. Identity, policy and classification

- Producer identity is a JANUS principal reference, verified at the authenticated service boundary.
- A payload-supplied `producer_id`, `actor_id`, classification or audience is an assertion, not proof. Bind authoritative identity and authorization context at NEXUS/verified ingress.
- Classification and compartment labels must be validated against policy; a producer cannot downgrade its own data.
- Audience is an allow-list, not a broadcast default.
- Purpose and policy version are mandatory for governed cross-domain exchange.
- Consumer authorization is evaluated at delivery/read time, not inferred from the fact that an event was accepted.
- Integrity signatures must cover a canonical serialization of immutable event context and data; key rotation requires key IDs and verification overlap.
- Redaction must create a new derived event with provenance; never mutate the original event silently.

## 7. Event lifecycle and acknowledgements

Keep the following states distinct:
1. `received`: authenticated ingress parsed the request.
2. `validated`: schema and policy checks passed.
3. `queued`: durable delivery record committed.
4. `delivered`: destination endpoint accepted the transport request.
5. `processed`: destination application completed its business handling.
6. `rejected`: policy/schema/authentication denied the event.
7. `retrying`: transient delivery failure scheduled.
8. `dead_lettered`: retry budget exhausted or permanent delivery failure.
9. `expired`: retention/expiry policy ended delivery eligibility.

HTTP 202 or an enqueue result means queued/accepted by that boundary only; it does not mean delivered or processed. Consumer business acknowledgement must be explicit and correlated to event ID.

## 8. Ordering, replay and retention

- Default ordering guarantee: per producer + partition key only; do not promise global ordering.
- Define partition key by domain semantics (asset, observation stream, incident, device, or workflow).
- Include producer sequence where strict per-stream ordering is required; detect gaps and duplicates.
- At-least-once delivery is the baseline. Consumers must be idempotent.
- Exactly-once end-to-end processing is not claimed; use transactional inbox/outbox patterns where business effects require atomicity.
- Replay must preserve original event ID and occurrence time, add replay metadata, and reauthorize the replaying principal and every recipient.
- Retention and expiry are classification- and policy-dependent. No universal retention duration is asserted in this contract.
- DLQ redrive preserves event identity and idempotency key; redrive is an audited action with authorization and reason.

## 9. Error model

Use stable machine-readable codes and include retryability:
- `AUTHENTICATION_FAILED` (non-retryable until credentials corrected)
- `AUTHORIZATION_DENIED` (non-retryable without policy/permission change)
- `SCHEMA_INVALID` (non-retryable without producer correction)
- `SCHEMA_VERSION_UNSUPPORTED` (requires compatible consumer or migration)
- `DUPLICATE_EVENT` (idempotent success/duplicate receipt)
- `RATE_LIMITED` (retryable with backoff and optional retry-after)
- `DESTINATION_UNAVAILABLE` (retryable)
- `DELIVERY_TIMEOUT` (outcome may be uncertain; retry using same idempotency key)
- `POLICY_UNAVAILABLE` (fail closed for protected data)
- `INTEGRITY_INVALID` (quarantine; do not retry as ordinary transient failure)
- `PAYLOAD_TOO_LARGE` (non-retryable without transformation)

Do not return secrets, full sensitive payloads, or internal stack traces in public error details.

## 10. Producer/consumer ownership

| Domain | Producer owns | Consumers must preserve |
|---|---|---|
| DRACO | Observation, correlation, fusion, tracking facts | sensor provenance, uncertainty, observation time |
| HORUS | Orbital calculations, pass and Doppler facts | TLE/source epoch, calculation version, validity |
| CONSTELLATION | Satellite/remote-sensor telemetry | device identity, calibration, acquisition time |
| HERMES | Radio state and configured radio events | radio configuration provenance; TDL does not control radios |
| WAVE | Network/link state and access events | link identity, measurement time; TDL does not replace networking |
| MESH | Common operating picture reports | live/simulated flag, source and freshness |
| EDGE | Edge observations and synchronization receipts | offline origin time, local sequence, sync state |
| SENTINEL | Security alerts and incident/audit facts | verified actor, evidence chain, event integrity |

The table assigns domain ownership based on the repository inventory; individual event names and payloads require producer-level contract review before implementation.

## 11. Acceptance criteria

- Round-trip canonical event ↔ NEXUS envelope preserves all required fields.
- Round-trip through LAGRANGE and PULSAR preserves event ID, schema, classification, policy, purpose, correlation, causation, trace and provenance.
- Unknown major schema versions are rejected; compatible additive fields survive.
- Duplicate retries return stable duplicate receipts and do not duplicate business effects.
- Timestamp fields remain distinct and timezone-normalized.
- Unauthorized audience, invalid classification, missing purpose, and stale policy are rejected.
- Signature verification supports key ID rotation and fails closed on invalid signatures.
- Replay and DLQ redrive preserve original event identity and produce audit records.
- No secrets or bearer tokens appear in serialized fixtures, logs, or receipts.

## 12. Limitations

This is a proposed schema contract based on source inspection of NEXUS `interop.py`, the NEXUS LAGRANGE adapter model/router, LAGRANGE `app/main.py`, PULSAR `durable_delivery.py` and `delivery_runtime.py`, plus the repository inventory. No runtime compatibility tests were executed and no production schema registry or governance taxonomy was inspected.

**Milestone 4 conclusion:** adopt the canonical versioned event contract and compatibility adapters; retain existing service ownership and transport formats during migration.
