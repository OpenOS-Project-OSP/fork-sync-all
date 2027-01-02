"""Network-free conformance tests for the #1136 dispatch adapter boundary.

The fake provider is deliberately test-local. It cannot contact a real provider,
read credentials, or dispatch a workflow. These tests verify fail-closed ordering
and state correlation; they do not qualify a production adapter.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import uuid
from dataclasses import dataclass
from typing import Any


SECRET = "test-secret-must-never-escape"


class Denied(RuntimeError):
    pass


@dataclass(frozen=True)
class Request:
    operation_id: str
    provider: str = "github"
    instance: str = "https://github.example"
    repository: str = "org/repo"
    workflow_id: str = "ci.yml"
    event: str = "workflow_dispatch"
    ref: str = "refs/heads/topic"
    resolved_sha: str = "a" * 40
    inputs: tuple[tuple[str, str], ...] = (("mode", "test"),)


class FakeProvider:
    """Deterministic in-memory provider; writes are counted, never networked."""

    def __init__(self, *, accepted: bool = True, create_run: bool = True,
                 run_matches: bool = True, postcondition: bool = True,
                 timeout: bool = False, error_body: str = ""):
        self.accepted = accepted
        self.create_run = create_run
        self.run_matches = run_matches
        self.postcondition = postcondition
        self.timeout = timeout
        self.error_body = error_body
        self.write_count = 0
        self.runs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def dispatch(self, request: Request) -> dict[str, Any]:
        with self._lock:
            self.write_count += 1
            if self.timeout:
                raise TimeoutError(self.error_body or "provider timeout")
            if not self.accepted:
                return {"accepted": False, "error": self.error_body}
            if not self.create_run:
                return {"accepted": True, "run_id": None}
            run_id = "run-" + request.operation_id
            self.runs[run_id] = {
                "workflow_id": request.workflow_id if self.run_matches else "other.yml",
                "repository": request.repository,
                "ref": request.ref,
                "sha": request.resolved_sha if self.run_matches else "b" * 40,
                "state": "completed",
            }
            return {"accepted": True, "run_id": run_id}

    def lookup_run(self, run_id: str) -> dict[str, Any] | None:
        return self.runs.get(run_id)

    def verify_postcondition(self, run: dict[str, Any]) -> bool:
        return self.postcondition


class Harness:
    """Small test oracle for the required boundary ordering, not production code."""

    def __init__(self, provider: FakeProvider, *, connected: bool = True,
                 caller_exposes_dispatch: bool = True, supported_event: bool = True,
                 resolved_sha: str | None = None, authorization: bool = True):
        self.provider = provider
        self.connected = connected
        self.caller_exposes_dispatch = caller_exposes_dispatch
        self.supported_event = supported_event
        self.resolved_sha = resolved_sha
        self.authorization = authorization
        self.results: dict[str, dict[str, Any]] = {}

    def execute(self, request: Request) -> dict[str, Any]:
        if request.operation_id in self.results:
            return self.results[request.operation_id]
        if not self.connected:
            raise Denied("connection unavailable")
        if not self.caller_exposes_dispatch:
            raise Denied("caller dispatch operation unavailable")
        if not self.supported_event or request.event != "workflow_dispatch":
            raise Denied("workflow event unsupported")
        if self.resolved_sha is not None and self.resolved_sha != request.resolved_sha:
            raise Denied("resolved revision changed")
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", request.resolved_sha):
            raise Denied("invalid resolved revision")
        if any(re.search(r"token|secret|password|private.?key|credential", key, re.I)
               for key, _ in request.inputs):
            raise Denied("secret-like input name")
        # This boolean models a trusted verifier result only for this test oracle.
        # A production implementation must call the trusted #1011 verifier.
        if not self.authorization:
            raise Denied("authorization denied")

        try:
            response = self.provider.dispatch(request)
        except TimeoutError:
            result = {"dispatch_state": "unknown", "run_state": "unknown",
                      "postcondition_state": "unknown"}
            self.results[request.operation_id] = result
            return result
        if not response["accepted"]:
            result = {"dispatch_state": "provider_rejected", "run_state": "not_created",
                      "postcondition_state": "not_checked"}
        elif not response.get("run_id"):
            result = {"dispatch_state": "provider_accepted", "run_state": "not_created",
                      "postcondition_state": "unknown"}
        else:
            run = self.provider.lookup_run(response["run_id"])
            identity_ok = bool(run) and all((
                run["workflow_id"] == request.workflow_id,
                run["repository"] == request.repository,
                run["ref"] == request.ref,
                run["sha"] == request.resolved_sha,
            ))
            if not identity_ok:
                result = {"dispatch_state": "provider_accepted", "run_state": "unknown",
                          "postcondition_state": "unknown"}
            else:
                verified = self.provider.verify_postcondition(run)
                result = {"dispatch_state": "provider_accepted", "run_state": run["state"],
                          "postcondition_state": "verified" if verified else "failed"}
        # Only safe, normalized state is retained. Provider error text is discarded.
        self.results[request.operation_id] = result
        return result


def request() -> Request:
    return Request(operation_id=str(uuid.uuid4()))


def test_denied_or_invalid_requests_perform_zero_provider_writes():
    cases = [
        {"connected": False},
        {"caller_exposes_dispatch": False},
        {"supported_event": False},
        {"resolved_sha": "c" * 40},
        {"authorization": False},
    ]
    for options in cases:
        provider = FakeProvider()
        with __import__("pytest").raises(Denied):
            Harness(provider, **options).execute(request())
        assert provider.write_count == 0


def test_invalid_sha_and_secret_bearing_input_are_denied_before_write():
    provider = FakeProvider()
    harness = Harness(provider)
    bad_sha = Request(operation_id=str(uuid.uuid4()), resolved_sha="not-a-sha")
    with __import__("pytest").raises(Denied):
        harness.execute(bad_sha)
    secret_input = Request(operation_id=str(uuid.uuid4()), inputs=(("access_token", SECRET),))
    with __import__("pytest").raises(Denied):
        harness.execute(secret_input)
    assert provider.write_count == 0


def test_duplicate_operation_id_returns_original_result_without_second_write():
    provider = FakeProvider()
    harness = Harness(provider)
    req = request()
    first = harness.execute(req)
    second = harness.execute(req)
    assert first == second
    assert provider.write_count == 1


def test_ambiguous_timeout_is_unknown_and_not_retried():
    provider = FakeProvider(timeout=True, error_body=SECRET)
    harness = Harness(provider)
    req = request()
    result = harness.execute(req)
    assert result["dispatch_state"] == "unknown"
    assert harness.execute(req) == result
    assert provider.write_count == 1
    assert SECRET not in json.dumps(result)


def test_provider_rejection_is_not_reported_as_success():
    provider = FakeProvider(accepted=False, error_body=SECRET)
    result = Harness(provider).execute(request())
    assert result["dispatch_state"] == "provider_rejected"
    assert result["run_state"] == "not_created"
    assert SECRET not in json.dumps(result)


def test_provider_acceptance_without_correlated_run_is_incomplete():
    result = Harness(FakeProvider(create_run=False)).execute(request())
    assert result == {"dispatch_state": "provider_accepted", "run_state": "not_created",
                      "postcondition_state": "unknown"}


def test_run_identity_or_revision_mismatch_is_not_success():
    result = Harness(FakeProvider(run_matches=False)).execute(request())
    assert result["dispatch_state"] == "provider_accepted"
    assert result["run_state"] == "unknown"
    assert result["postcondition_state"] == "unknown"


def test_completed_run_requires_independent_postcondition():
    result = Harness(FakeProvider(postcondition=False)).execute(request())
    assert result["run_state"] == "completed"
    assert result["postcondition_state"] == "failed"


def test_secret_material_in_provider_error_is_not_persisted():
    provider = FakeProvider(accepted=False, error_body=f"Authorization: Bearer {SECRET}")
    result = Harness(provider).execute(request())
    serialized = json.dumps(result)
    assert SECRET not in serialized
    assert "Authorization" not in serialized
    assert hashlib.sha256(SECRET.encode()).hexdigest() not in serialized
