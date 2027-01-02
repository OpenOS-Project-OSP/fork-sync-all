"""Adversarial, network-free conformance cases for the #1136 adapter contract.

This is a test oracle, not production dispatch code. No provider API, credentials,
or network access are available to the fake provider.
"""
from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor


class Denied(RuntimeError):
    pass


class FakeProvider:
    def __init__(self, *, rate_limited=False, fail_with_secret=False):
        self.rate_limited = rate_limited
        self.fail_with_secret = fail_with_secret
        self.write_count = 0
        self._lock = threading.Lock()

    def dispatch(self, operation_id):
        with self._lock:
            self.write_count += 1
            if self.rate_limited:
                return {"accepted": False, "code": "rate_limited"}
            if self.fail_with_secret:
                raise RuntimeError("Authorization: Bearer test-secret-value")
            return {"accepted": True, "run_id": f"run:{operation_id}"}


class ConformanceOracle:
    """Serializes operation IDs and checks the pre-writer qualification gates."""

    def __init__(
        self,
        provider,
        *,
        authenticated=True,
        api_reachable=True,
        discover_scope=True,
        dispatch_scope=True,
        run_lookup_scope=True,
        protected_environment_verified=True,
        authorization_state="fresh_approved",
    ):
        self.provider = provider
        self.authenticated = authenticated
        self.api_reachable = api_reachable
        self.discover_scope = discover_scope
        self.dispatch_scope = dispatch_scope
        self.run_lookup_scope = run_lookup_scope
        self.protected_environment_verified = protected_environment_verified
        self.authorization_state = authorization_state
        self._lock = threading.Lock()
        self._results = {}

    def execute(self, operation_id):
        # Locking across lookup + invocation models atomic idempotency in this oracle.
        with self._lock:
            if operation_id in self._results:
                return self._results[operation_id]
            gates = (
                self.authenticated,
                self.api_reachable,
                self.discover_scope,
                self.dispatch_scope,
                self.run_lookup_scope,
                self.protected_environment_verified,
                self.authorization_state == "fresh_approved",
            )
            if not all(gates):
                raise Denied("qualification or authorization gate failed")
            try:
                response = self.provider.dispatch(operation_id)
            except Exception:
                # Do not retain provider exception text or credentials.
                result = {"dispatch_state": "unknown", "failure_code": "provider_error"}
            else:
                if response["accepted"]:
                    result = {
                        "dispatch_state": "provider_accepted",
                        "run_id": response["run_id"],
                    }
                else:
                    result = {
                        "dispatch_state": "provider_rejected",
                        "failure_code": response["code"],
                    }
            self._results[operation_id] = result
            return result


def new_operation_id():
    return str(uuid.uuid4())


def test_each_authentication_and_permission_gate_denies_before_write():
    cases = (
        {"authenticated": False},
        {"api_reachable": False},
        {"discover_scope": False},
        {"dispatch_scope": False},
        {"run_lookup_scope": False},
    )
    for options in cases:
        provider = FakeProvider()
        oracle = ConformanceOracle(provider, **options)
        try:
            oracle.execute(new_operation_id())
        except Denied:
            pass
        else:
            raise AssertionError(f"expected denial for {options}")
        assert provider.write_count == 0


def test_unverified_protected_environment_denies_before_write():
    provider = FakeProvider()
    oracle = ConformanceOracle(provider, protected_environment_verified=False)
    try:
        oracle.execute(new_operation_id())
    except Denied:
        pass
    else:
        raise AssertionError("unverified protected environment must be denied")
    assert provider.write_count == 0


def test_missing_stale_expired_mismatched_replayed_or_denied_decision_denies():
    invalid_states = (
        "missing",
        "stale",
        "expired",
        "mismatched",
        "replayed",
        "denied",
        "unknown",
    )
    for state in invalid_states:
        provider = FakeProvider()
        oracle = ConformanceOracle(provider, authorization_state=state)
        try:
            oracle.execute(new_operation_id())
        except Denied:
            pass
        else:
            raise AssertionError(f"expected authorization denial for {state}")
        assert provider.write_count == 0


def test_concurrent_duplicate_operation_id_causes_one_provider_write():
    provider = FakeProvider()
    oracle = ConformanceOracle(provider)
    operation_id = new_operation_id()
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda _: oracle.execute(operation_id), range(48)))
    assert all(result == results[0] for result in results)
    assert provider.write_count == 1


def test_rate_limit_is_a_rejection_and_is_not_blindly_retried():
    provider = FakeProvider(rate_limited=True)
    oracle = ConformanceOracle(provider)
    operation_id = new_operation_id()
    first = oracle.execute(operation_id)
    second = oracle.execute(operation_id)
    assert first == second
    assert first == {
        "dispatch_state": "provider_rejected",
        "failure_code": "rate_limited",
    }
    assert provider.write_count == 1


def test_exception_path_redacts_provider_error_and_secret_material():
    provider = FakeProvider(fail_with_secret=True)
    oracle = ConformanceOracle(provider)
    result = oracle.execute(new_operation_id())
    rendered = repr(result)
    assert result == {
        "dispatch_state": "unknown",
        "failure_code": "provider_error",
    }
    assert "test-secret-value" not in rendered
    assert "Authorization" not in rendered
