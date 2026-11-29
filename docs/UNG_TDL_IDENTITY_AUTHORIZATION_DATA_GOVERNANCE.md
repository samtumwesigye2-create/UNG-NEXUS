# UNG-TDL Identity, Authorization and Data Governance Specification

Status: source-review baseline and integration requirements. This document does not authorize production changes.

Repositories reviewed:
- `UNG-IAM` (JANUS)
- `UNG-ATLAS`
- `-UNG-SENTINEL`
- `UNG-VAULT`

Review method: GitHub source and repository-tree inspection. No production endpoints were contacted, no credentials or deployment secrets were accessed, and no test suites were executed. Findings describe the reviewed source, not necessarily every separately deployed component or runtime override.

## 1. Executive decision

Keep JANUS as the single authoritative identity provider for human and machine principals. Do not create a parallel identity service for TDL.

Keep domain ownership:
- JANUS: identity lifecycle, authentication, sessions, service identities, roles, permissions, revocation and identity audit.
- ATLAS: service/capability registry, policy/classification catalog, dependency and governance metadata, certification and control-plane evidence.
- SENTINEL: security events, alerts, incidents, operational audit timelines and monitoring.
- VAULT: protected records, cryptographic operations, document markings, compartment enforcement, release approvals and chain of custody.
- NEXUS/TDL: transport and event interoperability, policy-context propagation, correlation and delivery receipts. It must not become an alternative identity or clearance authority.

TDL should carry authenticated identity references and governance metadata, not credentials, passwords, session tokens, private keys or raw secrets.

## 2. Findings from source review

### 2.1 JANUS / UNG-IAM

Positive foundations:
- Human and service identities share one identity store.
- Passwords use scrypt; bearer credentials are stored as SHA-256 hashes.
- Sessions and service credentials are independently represented and can be revoked.
- Authorization is permission-based through `require(permission)`.
- The Python SDK treats bearer tokens as opaque and provides deny-by-default permission checks.
- The integration contract already establishes JANUS as the sole long-term identity authority.
- MFA uses TOTP and AES-GCM encrypted factor storage when configured.
- SSO includes registered client/redirect validation and short-lived one-time authorization codes; a separate SSO router also implements PKCE-oriented code flow.

Gaps and risks:
1. IAM audit helper catches all exceptions and silently ignores audit-write failures. Security-sensitive operations can therefore succeed without a durable audit record.
2. Service credentials may be created without expiry when `ttl_seconds` is omitted; ecosystem bootstrap credentials also use no expiry. Require explicit bounded lifetimes for new TDL-facing credentials and document any legacy exceptions.
3. Permission and role seeding is additive. Removed permissions are not automatically removed from existing role mappings; governance needs explicit versioned reconciliation and drift reporting.
4. The main SSO exchange and the SSO router have different code-flow designs and client configuration behavior. Consolidate the supported contract and test redirect validation, PKCE, one-time use, expiry and revocation consistently.
5. The main IAM app exposes a local/SQLite development fallback and production PostgreSQL path. Deployment configuration must confirm production uses PostgreSQL and that backups/restore are tested.
6. The current integration contract is a useful baseline, but it does not yet define a versioned service-identity claim contract for TDL event envelopes.

Required JANUS changes (specification only):
- Provide a stable introspection contract with issuer, subject, identity type, active state, audience, issued-at, expiry, authentication context and permission version.
- Use service-specific, audience-restricted, expiring credentials; rotate and revoke independently.
- Add a durable audit-outbox or equivalent transactional audit guarantee for privileged identity, permission, credential, MFA and revocation operations.
- Publish permission catalog versions and role-to-permission change history.
- Define one canonical SSO flow and deprecate the competing path only after client migration.
- Require MFA/step-up authentication for high-impact human actions; machine identities use workload credentials, not human MFA.
- Do not put bearer tokens or secret material into TDL events, logs, traces or receipts.

### 2.2 ATLAS

Positive foundations:
- ATLAS has a capability registry, health probes and a broad control-plane model.
- The control plane models assets, dependencies, traces, evidence, backups, service credential metadata, policies, classifications, records, metrics and certifications.
- Classification seed values describe retention, encryption, export and destruction rules.
- Evidence records include a previous hash and event hash.

Critical gaps:
1. `capability_registry.py` stores registry entries in a process-local dictionary protected only by an in-process lock. Entries disappear on restart and are not shared across replicas.
2. Registry endpoints in `app.py` (register, list, get, discover) do not show JANUS authentication or permission checks.
3. Control-plane routes in `control_plane.py` do not show authentication or authorization dependencies. Sensitive endpoints include policies, classifications, evidence, credentials, records and backups.
4. Control-plane SQLite defaults to `/tmp/atlas-control.db`; this is not a production durability guarantee and may be ephemeral.
5. Credential records in ATLAS store metadata, not a demonstrated secret-safe credential issuance/rotation integration with JANUS. JANUS must remain the issuer and revocation authority.
6. Evidence verification checks previous-hash linkage but does not recompute each event hash from the stored event fields. A modified event and matching downstream chain could evade the current verification logic.
7. Several write endpoints accept actor identity as request data rather than deriving it from an authenticated JANUS principal.

Required ATLAS changes:
- Persist registry state in a durable shared database; add migrations, uniqueness constraints, health/readiness checks and multi-replica tests.
- Protect every registry/control-plane route with JANUS authentication and granular permissions.
- Derive actor identity from validated JANUS claims, never caller-supplied actor strings.
- Keep secrets out of ATLAS. Store JANUS credential IDs, service/target IDs, status, expiry and rotation metadata only.
- Recompute the complete evidence hash chain during verification using a canonical serialization; make evidence append atomic and tamper-evident.
- Define governance permissions separately for registry administration, policy publication, classification changes, evidence read/write, backup attestation and certification.
- Version and sign policy/classification publications; require approval for changes that lower protection or retention.
- Ensure policy and classification caches in downstream systems have explicit versions, expiry and fail-closed behavior.

### 2.3 SENTINEL

Positive foundations:
- User-facing alert, incident and operational-event routes call JANUS introspection and check permissions.
- The VAULT ingest channel uses HMAC-SHA256 signatures, a freshness window, nonce uniqueness and event IDs.
- PostgreSQL tables persist ingest nonces and event-id mappings.
- Critical events and selected high-severity military record events can automatically open incidents.
- Operational events support entity timelines and source/module filtering.

Gaps and risks:
1. Operational event `actor_id` is accepted from the request body. SENTINEL authenticates the caller but does not bind the recorded actor to the validated JANUS principal.
2. Operational audit writes use a broad `sentinel.alerts.write` permission rather than a dedicated append-only audit permission.
3. VAULT-to-SENTINEL uses a shared static HMAC secret. The reviewed interface has no key ID, rotation overlap or asymmetric workload identity contract.
4. Nonce records are retained for 24 hours and event-ID mappings for 30 days. Replay/idempotency guarantees therefore have finite retention and must be documented against the maximum TDL retry/replay horizon.
5. The nonce is inserted before the duplicate event lookup. A duplicate event with a fresh nonce can return the prior event, but consumes a new nonce; this is safe for deduplication but should be covered by tests and transaction semantics.
6. The operational audit model does not require a correlation/trace ID, request ID, authorization decision, policy version or classification metadata.

Required SENTINEL changes:
- Derive actor identity and identity type from JANUS; preserve source system separately from actor.
- Introduce dedicated permissions for audit append, audit read, incident management and security administration.
- Prefer workload identity/mTLS or signed asymmetric service assertions for service-to-service ingestion; if HMAC remains temporarily, support key IDs, rotation overlap, strict secret isolation and bounded replay windows.
- Define replay retention to exceed the maximum supported TDL retry and replay horizon, or retain durable event-id tombstones for the full audit-retention period.
- Require correlation ID, event ID, source system, actor subject, action, result, event time, receive time, classification, policy version and integrity metadata.
- Make audit ingestion append-only for ordinary callers; corrections should be separate linked events, not mutation of historical records.

### 2.4 VAULT

Positive foundations:
- VAULT introspects JANUS bearer credentials and fails closed when JANUS is unavailable.
- The auth layer maps JANUS roles to a clearance level and permissions to compartments.
- The access-policy module explicitly checks clearance, compartments, purpose and independent approvals; self-approval is excluded.
- Document markings state that color is not authorization.
- Production configuration rejects the local key backend unless an explicit override is set.
- Key-provider abstractions support AWS KMS, GCP KMS and HashiCorp Vault Transit.
- The audit module builds a sequential hash chain and recomputes hashes during verification.

Gaps and risks:
1. The auth layer derives clearance from broad roles (for example, platform-admin/security-admin/service) rather than a dedicated authoritative clearance/compartment grant model. Role membership alone should not imply sensitive data clearance.
2. The shown `access_policy.authorize` context contains tier, clearance, compartments, purpose and approvers, but the reviewed helper itself does not resolve these values from JANUS or validate approver identities. Integration must ensure these values are derived from authoritative grants and authenticated approval records.
3. `owner_id` is accepted by the authorization function but is not used in the shown decision logic. Ownership semantics need an explicit policy, not an implied bypass.
4. The authorization helper requires the configured number of distinct approver IDs but does not itself prove that approvers are authenticated, active, authorized for the compartment, or authorized for the specific release action.
5. VAULT audit chaining uses a PostgreSQL advisory transaction lock, which is a useful serialization control; operational verification and alerting on chain failure still need to be part of the integration contract.
6. Production managed-key enforcement is present in configuration, but actual deployed key backend and key lifecycle cannot be established from source alone.

Required VAULT changes:
- JANUS remains identity authority; clearance and compartment grants must be explicit, versioned attributes with grantor, scope, validity window and revocation.
- Derive the authorization context from a validated JANUS principal plus current policy and resource metadata. Never accept client-supplied clearance, tier or compartments as authoritative.
- Bind each approval to an authenticated approver subject, exact object/version, requested action, purpose, policy version, timestamp and expiry.
- Enforce separation of duties and prohibit requester self-approval; validate all approvers against current JANUS permissions and clearance at approval time and execution time.
- Define owner access explicitly and remove unused parameters if ownership is not part of the policy.
- Emit signed, correlated audit events to SENTINEL for access grants/denials, reads of highly classified records, releases, redactions, key operations, deletion and approval decisions.
- Confirm managed KMS backend, rotation, recovery, backup and restore behavior in deployment evidence.

## 3. Canonical TDL security context

TDL events should carry references and policy context, not reusable credentials.

Minimum envelope security metadata:
- `event_id`: globally unique immutable event identifier.
- `correlation_id` and `causation_id`: end-to-end workflow trace.
- `source_system`: registered service ID.
- `actor`: JANUS subject ID and identity type (human/service); omit personal display data unless required.
- `audience`: intended receiving service or service class.
- `action`: domain action being requested or reported.
- `resource`: resource type and stable ID.
- `classification`: canonical ATLAS classification name and policy version.
- `compartments`: references to authorized compartments where applicable; never treat an untrusted event field as a grant.
- `purpose`: declared business/operational purpose.
- `authn_context`: authentication method/assurance reference, not the token.
- `permission_snapshot`: optional permission version/reference, not a substitute for request-time authorization.
- `issued_at`, `expires_at`, `received_at`.
- `integrity`: signer/key ID and signature metadata where required.

Never include:
- passwords, API keys, bearer/session tokens, refresh tokens, MFA seeds, private keys, raw KMS material or recovery codes.
- client-supplied assertions of clearance or approval without verifiable references.

## 4. Authorization decision sequence

1. Authenticate the caller using JANUS-issued human session or service identity.
2. Validate token/credential status, issuer, audience, expiry and active identity.
3. Resolve the service subject and current permission set from JANUS.
4. Resolve resource classification and policy version from ATLAS/owning domain.
5. Resolve clearance and compartments from authoritative grants; do not infer them from display name or generic administrator role.
6. Evaluate action permission, purpose, resource scope and separation-of-duties requirements.
7. For sensitive actions, require step-up authentication or independent approvals.
8. Record allow/deny decision with actor, resource, policy version and correlation ID.
9. Execute the domain action.
10. Emit immutable result/audit event to SENTINEL and correlate the delivery receipt.

If JANUS, ATLAS policy data or required approval evidence is unavailable, deny protected writes/releases by default. Any read-only emergency mode must be explicitly scoped, time-limited, audited and approved in advance.

## 5. Permission namespace proposal

Keep current permissions backward-compatible while introducing precise scopes.

- JANUS: `iam.identity.read`, `iam.identity.manage`, `iam.role.manage`, `iam.permission.publish`, `iam.service.issue`, `iam.service.revoke`, `iam.audit.read`.
- ATLAS: `atlas.registry.read`, `atlas.registry.write`, `atlas.policy.read`, `atlas.policy.publish`, `atlas.classification.read`, `atlas.classification.publish`, `atlas.evidence.append`, `atlas.evidence.verify`, `atlas.backup.attest`, `atlas.certification.manage`.
- SENTINEL: `sentinel.audit.append`, `sentinel.audit.read`, `sentinel.alert.read`, `sentinel.alert.manage`, `sentinel.incident.manage`, `sentinel.security.admin`.
- VAULT: `vault.object.read`, `vault.object.write`, `vault.release.request`, `vault.release.approve`, `vault.object.redact`, `vault.object.delete`, `vault.key.manage`, `vault.audit.read`.

The list is a proposed target namespace, not a statement that these permissions currently exist. Map legacy permissions through a versioned migration table; do not grant new permissions automatically to all existing roles.

## 6. Integration contracts and API boundaries

- JANUS exposes identity and authorization resolution. TDL consumers use the JANUS SDK or a supported introspection endpoint; they do not read JANUS database tables.
- ATLAS publishes versioned service registry, classification and policy metadata. TDL may cache public/low-risk metadata with explicit TTL; protected decisions must use current policy versions.
- SENTINEL accepts authenticated append-only audit/security events and returns durable event receipts.
- VAULT remains the only authority for protected object access, encryption, decryption, redaction, release and chain-of-custody operations.
- NEXUS transports events but must not make domain authorization decisions solely from routing metadata.
- LAGRANGE authenticates service transport; transport authentication does not replace resource-level authorization at the destination.

## 7. Acceptance gates before TDL security integration

### JANUS
- Human and service token introspection tests, including wrong audience, expiry, disabled identity and revocation.
- Service credential issuance, expiry, rotation and independent revocation tests.
- Permission-change propagation and stale-cache denial tests.
- Audit failure injection proves privileged changes cannot silently proceed without the required audit guarantee.
- Canonical SSO flow passes redirect, PKCE, code replay and expiry tests.

### ATLAS
- Unauthenticated registry and control-plane calls return 401.
- Authenticated caller without the specific permission returns 403.
- Registry state survives restart and is consistent across replicas.
- Evidence verification recomputes hashes and detects field tampering.
- Policy/classification changes are versioned, approved and auditable.
- Secrets are never returned from credential metadata endpoints.

### SENTINEL
- Spoofed actor ID is ignored/rejected; actor comes from JANUS.
- Audit append permission is separate from alert management.
- Invalid signature, expired timestamp, replayed nonce and duplicate event ID are tested.
- Key rotation works with bounded overlap and old-key retirement.
- Correlation and policy metadata are preserved end-to-end.

### VAULT
- Clearance and compartment are sourced from authoritative grants, not caller input or broad roles.
- Self-approval and unauthorized approver attempts fail.
- Approval binds exact object version, action and purpose.
- JANUS/ATLAS outage fails closed for protected operations.
- Managed KMS backend and recovery/rotation procedures are evidenced in production.
- Hash-chain verification failure raises a SENTINEL security event.

### End-to-end TDL
- Authenticated producer → NEXUS → LAGRANGE → destination authorization → SENTINEL audit receipt.
- No credential appears in event bodies, logs, traces or receipts.
- Correlation ID and event ID remain stable across retries.
- Policy version and classification remain traceable.
- Unauthorized and replayed events are rejected with durable denial records.
- Delivery acceptance and business authorization are represented as separate states.

## 8. Prioritized remediation sequence

P0 — before connecting protected TDL flows:
1. Add JANUS authorization to all ATLAS registry and control-plane routes.
2. Replace ATLAS in-memory registry and ephemeral default database with durable shared persistence.
3. Bind SENTINEL audit actor to the JANUS principal and add dedicated audit permissions.
4. Ensure VAULT clearance, compartments and approvals are authoritative and cryptographically/auditably bound to the action.
5. Prohibit credentials and secret material in TDL payloads.

P1 — before production-wide rollout:
1. Make JANUS security audit writes durable and observable.
2. Standardize SSO and service credential lifecycle.
3. Strengthen ATLAS evidence hash verification.
4. Introduce versioned ATLAS policy/classification publication and downstream policy-version checks.
5. Establish SENTINEL key rotation and replay retention contracts.

P2 — operational maturity:
1. Continuous permission and registry drift detection.
2. Cross-service authorization and revocation test suite.
3. KMS rotation/recovery drills and VAULT audit-chain monitoring.
4. Security event dashboards and end-to-end audit reconciliation.

## 9. Change-control boundary

This specification is documentation only. It does not modify JANUS, ATLAS, SENTINEL, VAULT, NEXUS, LAGRANGE or production deployments. Implement each remediation in its owning repository, with tests and a reviewed pull request. Do not bypass or weaken existing identity, classification, approval or cryptographic boundaries to accelerate TDL integration.

## 10. Review limitations

The review used repository source visible at the time of inspection. It did not validate live deployment variables, runtime network controls, reverse-proxy authentication, database grants, secret-manager policies, running worker replicas or deployed key-provider selection. Findings about missing route-level checks should therefore be verified against any external gateway/middleware before production changes, but the application itself should still enforce authorization as defense in depth.
