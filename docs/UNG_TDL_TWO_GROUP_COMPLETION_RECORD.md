# UNG-TDL Two-Group Completion Record

**Scope:** UNG-TDL transport, identity, governance, durable delivery, and integration verification  
**Status:** Implementation and verification work prepared in draft pull requests; not production-approved or deployed.

## Group 1 — Canonical ingress and durable integration

Implemented on this branch:
- CloudEvents-compatible canonical event validation with UNG governance metadata, schema-major compatibility, timezone enforcement, additive extension preservation, and recursive credential-field rejection.
- Explicit JANUS producer identity binding and audience, classification, purpose, and event-write permissions. Caller-provided producer identity cannot override the authenticated principal.
- Explicit audience-to-target configuration through NEXUS_TDL_AUDIENCE_TARGETS_JSON. Missing or invalid mappings fail closed; no audience-to-service mapping is inferred.
- A single PostgreSQL transaction inserts the canonical event ledger row and deterministic per-audience NEXUS message/outbox rows.
- Event ID and idempotency key are separately unique. Exact duplicates do not create another delivery; conflicting reuse returns 409.
- Full canonical event is retained in the outbox payload. The asynchronous outbox worker owns retries and DLQ; API acceptance means durable queueing, not downstream delivery.

Draft PR: https://github.com/samtumwesigye2-create/UNG-NEXUS/pull/13  
Base dependency: https://github.com/samtumwesigye2-create/UNG-NEXUS/pull/10

## Group 2 — Boundary verification and operational closure

Added NEXUS tests for:
- Canonical schema and governance validation.
- Explicit JANUS identity and policy decisions.
- Atomic acceptance, multi-audience fan-out, deterministic IDs, duplicate suppression, mapping fail-closed behavior, and idempotency collisions.
- Outbox success acknowledgement, transient retry, and permanent-failure dead-letter behavior.

NEXUS CI: passed on the integration branch. The focused TDL workflow and repository CI both completed successfully; pytest reported 34 passed, compileall passed, and the app import/health smoke check passed. Run IDs: 46223991918 (focused TDL CI) and 46223991863 (repository CI).

LAGRANGE:
- Draft PR https://github.com/samtumwesigye2-create/UNG-LAGRANGE/pull/2 contains synthetic signed-relay tests for valid forwarding, nonce replay, destination allow-list rejection, invalid signature, and downstream outage.
- Added CI workflows to the stacked branch and its base branch. No LAGRANGE-specific run was returned yet; CI status remains unverified.

PULSAR:
- Draft PR https://github.com/samtumwesigye2-create/Data-relay-server-/pull/14 contains synthetic generic-dispatch tests for allow-listed delivery, missing token, permanent HTTP failure, and retryable HTTP failure.
- The earlier successful Actions run (46222552273) executed only test_durable_delivery.py (2 passed) and did not execute the new generic-dispatch tests. A dedicated TDL dispatch workflow was then added and completed successfully: run 46223938148 executed both tests/test_generic_dispatch.py and test_durable_delivery.py. This is the verified PULSAR test result.

## Cross-service test boundary

The NEXUS, LAGRANGE, and PULSAR tests are synthetic boundary tests with mocked downstream HTTP/relay behavior. Together they cover the expected contracts and failure cases, but they are not a single live NEXUS → LAGRANGE → PULSAR round trip. No live endpoint, production credential, or real consumer was contacted. A true deployment-level round trip remains a release-gate test after configuration and review.

## Required before production

1. Review and merge the base NEXUS durable-outbox PR and this stacked integration PR in dependency order.
2. Seed explicit JANUS permissions for approved producers and audiences, classifications, and purposes; no broad role-derived grants.
3. Configure the approved NEXUS_TDL_AUDIENCE_TARGETS_JSON map and transport credentials in the deployment secret manager.
4. Confirm PULSAR target allow-list and scoped target tokens, LAGRANGE shared Redis replay store, and service-to-service trust configuration.
5. Run all newly added CI workflows and resolve failures.
6. Execute a controlled end-to-end staging test covering accepted event, fan-out, replay rejection, duplicate submission, downstream outage/retry, and DLQ recovery.
7. Complete SENTINEL actor attribution and VAULT explicit-clearance review alongside the companion IAM permissions work.

## Release boundary

All changes remain draft and unmerged. No production configuration, secrets, databases, services, or deployments were modified. Do not treat this record as production readiness or an operational certification.
