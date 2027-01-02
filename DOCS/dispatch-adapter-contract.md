# FSA provider-neutral dispatch adapter contract (issue #1136)

## Status and ownership

This is the normative contract proposal for the single provider-adapter boundary
owned by [#1136](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1136).
It is not a second dispatcher, queue, scheduler, credential store, authorization
authority, or workflow registry.

- **#1011** remains the only operation-bound authorization authority.
- **#1136** owns this provider-neutral adapter contract and provider adapters.
- **#1175** owns workflow-to-engine binding.
- **#1168** owns canonical engine/capability registration.

The companion
[dispatch-adapter-contract.schema.json](schemas/dispatch-adapter-contract.schema.json)
defines version-1 request and result envelopes. Schema validation is necessary,
not sufficient, for execution.

## Required adapter boundary

Each provider adapter must implement the same logical operations:

1. **Discover** — read-only lookup of the provider instance, repository/project,
   workflow/pipeline identity, supported event types, input schema, ref rules,
   protected-environment requirements, and provider-side policy metadata.
2. **Resolve** — read-only resolution of the requested ref to one exact Git
   object ID. The resolved object must be the object later bound to dispatch.
3. **Qualify** — report authenticated principal, non-secret credential
   provenance, API reachability, and operation-specific read, dispatch, and
   run-lookup permissions. Evidence must be obtained from the provider, be
   timestamped, and be bound to the instance and repository.
4. **Invoke** — the only writer operation. It must be unreachable unless the
   trusted #1011 verifier accepts a fresh, immutable, operation-bound decision
   for the exact provider instance, repository, workflow, event, ref, resolved
   SHA, normalized inputs, principal, risk class, and operation ID.
5. **Correlate** — independently locate the resulting provider run and verify
   its workflow identity, repository, ref, and resolved SHA. “Accepted” is not
   “run created”, and “run created” is not “completed”.
6. **Verify postcondition** — report completion and independently verified
   outcome separately. A provider response or guessed “latest run” is not
   sufficient correlation.

The adapter must expose explicit capability discovery. A configured connection,
valid credential, or provider permission does not prove that the caller's tool
surface actually exposes an invocation operation.

## Request and idempotency invariants

- operation_id is generated once and remains stable across retries.
- The request is immutable after authorization. Any change to target, ref, SHA,
  event, inputs, principal, or risk invalidates the prior authorization.
- The request is pinned to both the human-readable ref and resolved Git object
  ID. The provider must reject a changed or ambiguous target.
- The adapter must detect duplicate operation IDs and return the original
  operation outcome; it must not silently create a second run.
- Input names must not carry credential material. Secrets are referenced only
  through an approved provider-side secret mechanism and never serialized into
  the request, logs, evidence, or result.
- All timestamps are timezone-aware. Evidence has a bounded freshness policy.
- Unknown, stale, contradictory, incomplete, or unauthenticated evidence fails
  closed.

The request schema is a planning/transport envelope, **not** an authorization
token. A string reference to an authorization decision is deliberately not
accepted as proof. The implementation must obtain and verify the decision
through the trusted #1011 verifier at the final writer boundary.

## Result state model

The result envelope deliberately separates three axes:

| Axis | Values | Meaning |
|---|---|---|
| Dispatch | provider_accepted, provider_rejected, unknown | Whether the provider accepted the request |
| Run | not_created, queued, in_progress, completed, failed, cancelled, unknown | Independently correlated run lifecycle |
| Postcondition | not_checked, verified, failed, unknown | Independent verification of the requested outcome |

A provider acceptance without a correlated run remains incomplete. A run with a
different ref or SHA is a correlation failure, not success. A completed run
without a verified postcondition remains incomplete. Timeouts and ambiguous
provider responses return unknown; they must not be converted to success or
blindly retried as a new operation.

## Security and containment requirements

- Never log or return tokens, passwords, private keys, authorization headers,
  or secret values. Redact provider error bodies before persistence.
- Do not bypass provider branch protection, required reviewers, protected
  environments, deployment approvals, or token scopes.
- No implicit force-push, merge, settings change, credential rotation,
  mirror propagation, release, deployment, or default-branch mutation.
- Discovery and qualification remain read-only.
- The adapter must not implement its own authorization policy or cache a prior
  #1011 approval as reusable authority.
- Provider-specific code may be migrated behind this contract only after
  parity tests prove that the existing safety behavior is preserved.

## Required deterministic conformance cases

The fake-provider suite must cover at least:

- missing connection, unavailable adapter, unauthenticated principal, and
  unreachable provider API;
- missing discovery, dispatch, and run-lookup scopes independently;
- a connected provider when the caller surface exposes no dispatch operation;
- dispatch permission without support for the selected workflow/event;
- invalid or changed ref/SHA, unsupported event, malformed inputs, and
  protected-environment policy not verified;
- missing, stale, expired, mismatched, replayed, or denied #1011 decisions;
- duplicate operation ID and concurrent duplicate invocation;
- rate limiting, timeout, provider rejection, and accepted-but-no-run;
- run identity/ref/SHA mismatch, incomplete run, failed run, and
  postcondition mismatch;
- secret redaction in normal results, exceptions, and provider error bodies.

A network-free, test-local harness is provided in
`tests/test_dispatch_adapter_fake_provider.py`. It exercises denied-request
zero-write behavior, caller-surface and event gating, exact-SHA checks,
secret-like input rejection, duplicate-operation idempotency, ambiguous timeout,
provider rejection, accepted-without-run, run identity/revision mismatch,
postcondition failure, and safe result redaction. It is a contract test oracle,
not production adapter code or evidence of live provider readiness.

The adversarial companion suite in `tests/test_dispatch_adapter_adversarial.py`
adds test-local checks for authentication, API reachability, each permission
scope, protected-environment qualification, missing/stale/expired/mismatched/
replayed/denied authorization states, concurrent duplicate operation IDs, rate
limiting, and exception-path secret redaction. Together, the two fake-provider
suites exercise the listed negative paths as a contract oracle. They still do
not implement or authenticate the trusted #1011 verifier, exercise real provider
adapters, or establish live provider readiness.

Tests must assert that every denied, invalid, unknown, or inconclusive case
performs zero provider writes. The fake provider must be deterministic and
network-free. These tests do not establish live provider readiness.

## Acceptance gates

Do not mark #1136 operational, bind it as an executable workflow in #1175, or
promote it in #1168 until all of the following are independently evidenced:

1. trusted #1011 verifier integrated at every final writer boundary;
2. provider adapters implement discovery, resolution, qualification, invocation,
   correlation, and postcondition verification;
3. the caller tool surface exposes a genuine dispatch operation;
4. deterministic fake-provider conformance tests pass, including zero-write
   assertions for denied cases;
5. exact-head hosted CI and independent review pass;
6. live qualification is performed only on an explicitly authorized,
   disposable test target, without broad or production dispatch.

Until then, the existing offline qualification evaluator remains evidence-input
validation only, and the current generic FSA workflow adapter remains plan-only.
