"""ARCE mock-only handoff and lifecycle contract checks.

Pure validation helpers only: no I/O, provider adapters, runner launch, leases,
artifact transfer, credential access, or cleanup side effects.
"""
import hashlib
import json
import re

SHA256 = re.compile(r"^[0-9a-f]{64}$")
SHA = re.compile(r"^[0-9a-f]{40,64}$")
MAX_ARTIFACTS = 32
MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
STATES = {"pending", "ready", "running", "succeeded", "failed", "denied",
          "cancelled", "timed_out", "blocked", "partially_verified", "contaminated"}
TRANSITIONS = {
    "pending": {"ready", "blocked", "denied", "cancelled"},
    "ready": {"running", "denied", "cancelled", "blocked"},
    "running": {"succeeded", "failed", "denied", "cancelled", "timed_out",
                "partially_verified", "contaminated"},
    "failed": {"ready", "blocked"},
    "partially_verified": {"succeeded", "blocked", "contaminated"},
}


class HandoffError(ValueError):
    """Raised when a mock handoff or lifecycle record violates its contract."""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def transition(current, target, *, retry_safe=False, idempotency_key=None,
               attempt=1, max_attempts=1):
    """Validate one stage-state transition; this never executes the stage."""
    if (not isinstance(current, str) or current not in STATES
            or not isinstance(target, str) or target not in STATES):
        raise HandoffError("unknown stage state")
    if target not in TRANSITIONS.get(current, set()):
        raise HandoffError(f"transition {current}->{target} is not permitted")
    if current == "failed" and target == "ready":
        if retry_safe is not True or not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise HandoffError("retry requires explicit safety and idempotency declaration")
        if type(attempt) is not int or type(max_attempts) is not int or not 1 <= attempt < max_attempts <= 3:
            raise HandoffError("retry attempt budget exhausted or invalid")
    return {"from": current, "to": target, "execution_performed": False}


def cancel_chain(stage_states):
    """Return a deterministic cancellation proposal; no backend cancellation occurs."""
    if not isinstance(stage_states, dict) or not stage_states:
        raise HandoffError("stage_states must be a non-empty object")
    result = {}
    for stage_id, state in sorted(stage_states.items()):
        if not isinstance(stage_id, str) or not stage_id:
            raise HandoffError("stage id is invalid")
        if not isinstance(state, str) or state not in STATES:
            raise HandoffError(f"unknown stage state for {stage_id}")
        result[stage_id] = "cancelled" if state in {"pending", "ready", "running", "failed", "partially_verified"} else state
    return {"stage_states": result, "backend_cancellation_requested": False,
            "lease_cleanup_verified": False, "execution_performed": False}


def verify_handoff(manifest, *, expected_operation_id, expected_source,
                   expected_plan_digest, expected_producer_stage,
                   expected_consumer_stage, declared_outputs,
                   consumed_manifest_ids=()):
    """Validate a synthetic attestation; does not fetch or hash artifact bytes."""
    if not isinstance(manifest, dict):
        raise HandoffError("manifest must be an object")
    required = {"manifest_id", "operation_id", "source", "plan_digest",
                "producer_stage", "consumer_stage", "artifacts"}
    if set(manifest) != required:
        raise HandoffError("manifest fields do not match the handoff contract")
    mid = manifest["manifest_id"]
    if not isinstance(mid, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", mid):
        raise HandoffError("manifest_id is invalid")
    if mid in set(consumed_manifest_ids):
        raise HandoffError("manifest replay detected")
    if manifest["operation_id"] != expected_operation_id:
        raise HandoffError("operation identity mismatch")
    if manifest["source"] != expected_source:
        raise HandoffError("source identity mismatch")
    if manifest["plan_digest"] != expected_plan_digest or not isinstance(expected_plan_digest, str) or not SHA256.fullmatch(expected_plan_digest):
        raise HandoffError("plan digest mismatch or invalid")
    if manifest["producer_stage"] != expected_producer_stage or manifest["consumer_stage"] != expected_consumer_stage:
        raise HandoffError("producer or consumer stage mismatch")
    artifacts = manifest["artifacts"]
    if not isinstance(artifacts, list) or not 1 <= len(artifacts) <= MAX_ARTIFACTS:
        raise HandoffError("artifact count is outside the permitted bound")
    declared = set(declared_outputs)
    seen = set()
    for item in artifacts:
        if not isinstance(item, dict) or set(item) != {"name", "sha256", "observed_sha256", "size_bytes"}:
            raise HandoffError("artifact entry has unexpected fields")
        name = item["name"]
        if not isinstance(name, str) or not name or name not in declared or name in seen:
            raise HandoffError("artifact is undeclared, invalid, or duplicated")
        seen.add(name)
        if not isinstance(item["sha256"], str) or not SHA256.fullmatch(item["sha256"]):
            raise HandoffError("artifact digest is invalid")
        if item["observed_sha256"] != item["sha256"]:
            raise HandoffError("artifact digest attestation mismatch")
        size = item["size_bytes"]
        if type(size) is not int or not 0 <= size <= MAX_ARTIFACT_BYTES:
            raise HandoffError("artifact size is outside the permitted bound")
    return {"manifest_id": mid, "accepted": True, "artifact_count": len(artifacts),
            "artifact_bytes_verified": False, "transfer_performed": False,
            "authorization_evaluated": False}


def make_checkpoint(*, operation_id, source, plan_digest, completed_stages,
                    pending_stages, checkpoint_id):
    """Build a content-addressed synthetic checkpoint proposal."""
    if not isinstance(operation_id, str) or not operation_id:
        raise HandoffError("operation_id is invalid")
    if not isinstance(source, dict) or set(source) != {"repository", "commit_sha", "tree_sha"}:
        raise HandoffError("source identity is invalid")
    if any(not isinstance(source[k], str) or not SHA.fullmatch(source[k]) for k in ("commit_sha", "tree_sha")):
        raise HandoffError("source revision is invalid")
    if not isinstance(plan_digest, str) or not SHA256.fullmatch(plan_digest):
        raise HandoffError("plan digest is invalid")
    if not isinstance(checkpoint_id, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", checkpoint_id):
        raise HandoffError("checkpoint_id is invalid")
    for values, field in ((completed_stages, "completed_stages"), (pending_stages, "pending_stages")):
        if not isinstance(values, list) or any(not isinstance(x, str) or not x for x in values) or len(values) != len(set(values)):
            raise HandoffError(f"{field} must be a unique string array")
    if set(completed_stages) & set(pending_stages):
        raise HandoffError("checkpoint stages overlap")
    body = {"schema_version": "arce.checkpoint.v1", "checkpoint_id": checkpoint_id,
            "operation_id": operation_id, "source": source, "plan_digest": plan_digest,
            "completed_stages": sorted(completed_stages), "pending_stages": sorted(pending_stages),
            "resume_status": "proposed_only"}
    return {**body, "checkpoint_digest": digest(body),
            "resume_performed": False, "authorization_evaluated": False}


def verify_checkpoint(checkpoint, *, operation_id, source, plan_digest):
    """Verify only the canonical checkpoint payload, not response metadata."""
    body_fields = {
        "schema_version", "checkpoint_id", "operation_id", "source",
        "plan_digest", "completed_stages", "pending_stages", "resume_status",
    }
    expected_fields = body_fields | {
        "checkpoint_digest", "resume_performed", "authorization_evaluated",
    }
    if not isinstance(checkpoint, dict) or set(checkpoint) != expected_fields:
        raise HandoffError("checkpoint is malformed")
    body = {key: checkpoint[key] for key in body_fields}
    if checkpoint["checkpoint_digest"] != digest(body):
        raise HandoffError("checkpoint integrity mismatch")
    if checkpoint["resume_performed"] is not False or checkpoint["authorization_evaluated"] is not False:
        raise HandoffError("checkpoint response metadata is invalid")
    if body["operation_id"] != operation_id or body["source"] != source or body["plan_digest"] != plan_digest:
        raise HandoffError("checkpoint identity mismatch")
    if body["schema_version"] != "arce.checkpoint.v1" or body["resume_status"] != "proposed_only":
        raise HandoffError("checkpoint is not resumable under the mock contract")
    if not isinstance(body["checkpoint_id"], str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", body["checkpoint_id"]):
        raise HandoffError("checkpoint_id is invalid")
    for field in ("completed_stages", "pending_stages"):
        values = body[field]
        if not isinstance(values, list) or any(not isinstance(x, str) or not x for x in values) or len(values) != len(set(values)):
            raise HandoffError(f"{field} must be a unique string array")
    if set(body["completed_stages"]) & set(body["pending_stages"]):
        raise HandoffError("checkpoint stages overlap")
    return {"checkpoint_id": body["checkpoint_id"], "integrity_valid": True,
            "resume_performed": False, "authorization_evaluated": False}
