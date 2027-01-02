# ARCE mock handoff and lifecycle contracts

This companion slice adds pure, offline contract checks for handoff attestations,
stage-state transitions, cancellation proposals, and checkpoint integrity.

## Boundaries

- `scripts/agnostic_runner_chainloader_handoff.py` performs deterministic in-memory validation only.
- It does not fetch artifact bytes, calculate a digest over external files, transfer artifacts, invoke runners, request backend cancellation, acquire/release leases, resume work, or clean up infrastructure.
- An `observed_sha256` field is only an attestation supplied to the validator. The result deliberately reports `artifact_bytes_verified=false`.
- Cancellation output is a proposal. It deliberately reports backend cancellation and lease cleanup as unperformed/unverified.
- Checkpoints are content-addressed over their canonical JSON representation and bound to operation ID, source commit/tree, and plan digest. Verification does not resume execution.
- Retry transition checks require an explicit safety declaration, a non-empty idempotency declaration, and a remaining bounded attempt. This is not proof of durable idempotency.

## Contracts

- Handoff manifests bind producer and consumer stage identities, operation/source identity, plan digest, declared output names, bounded artifact count/size, and matching SHA-256 attestations.
- Previously consumed manifest IDs are rejected to make replay detection explicit at the caller boundary.
- Stage-state transitions are allowlisted; terminal outcomes cannot be silently re-entered.
- Cancellation marks only nonterminal mock stage states as cancelled and makes no claim about external process or lease cleanup.
- Checkpoint integrity and identity are verified before a future owner could consider resume.

## Validation

Run:

    python -m unittest tests.test_agnostic_runner_chainloader_handoff

All fixtures and tests are synthetic. Passing these tests establishes only that the local contract helpers reject the covered malformed records. It does not qualify a runner, verify artifact bytes, authenticate provenance, evaluate #1011 authorization, or establish live execution readiness.

## Follow-up input hardening

Lifecycle transition validation checks that both state values are strings before set membership or transition lookup. Malformed JSON values such as arrays, objects, null, or numbers are rejected with the contract's `HandoffError` rather than leaking a Python `TypeError`. Regression tests cover malformed values in both state positions. This remains input validation only; it does not add execution behavior.
