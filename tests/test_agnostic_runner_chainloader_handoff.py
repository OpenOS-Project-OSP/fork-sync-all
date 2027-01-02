import copy
import unittest
from scripts.agnostic_runner_chainloader_handoff import (
    HandoffError, cancel_chain, make_checkpoint, transition, verify_checkpoint,
    verify_handoff,
)

SOURCE = {"repository": "example/project", "commit_sha": "a" * 40, "tree_sha": "b" * 40}
PLAN = "c" * 64
ARTIFACT = "d" * 64


class HandoffContractTests(unittest.TestCase):
    def manifest(self):
        return {
            "manifest_id": "build-output-1", "operation_id": "op-1", "source": SOURCE,
            "plan_digest": PLAN, "producer_stage": "build", "consumer_stage": "test",
            "artifacts": [{"name": "package.tar", "sha256": ARTIFACT,
                           "observed_sha256": ARTIFACT, "size_bytes": 1024}],
        }

    def verify(self, manifest, **overrides):
        args = dict(expected_operation_id="op-1", expected_source=SOURCE,
                    expected_plan_digest=PLAN, expected_producer_stage="build",
                    expected_consumer_stage="test", declared_outputs=["package.tar"])
        args.update(overrides)
        return verify_handoff(manifest, **args)

    def test_valid_handoff_is_attested_but_not_transferred_or_authorized(self):
        result = self.verify(self.manifest())
        self.assertTrue(result["accepted"])
        self.assertFalse(result["transfer_performed"])
        self.assertFalse(result["artifact_bytes_verified"])
        self.assertFalse(result["authorization_evaluated"])

    def test_handoff_rejects_source_stage_and_operation_substitution(self):
        for field, value in (("operation_id", "other"), ("source", {**SOURCE, "commit_sha": "e" * 40}),
                             ("producer_stage", "other"), ("consumer_stage", "other")):
            m = self.manifest()
            m[field] = value
            with self.subTest(field=field), self.assertRaises(HandoffError):
                self.verify(m)

    def test_handoff_rejects_digest_mismatch_undeclared_output_and_replay(self):
        m = self.manifest()
        m["artifacts"][0]["observed_sha256"] = "e" * 64
        with self.assertRaisesRegex(HandoffError, "digest attestation"):
            self.verify(m)
        m = self.manifest()
        with self.assertRaisesRegex(HandoffError, "undeclared"):
            self.verify(m, declared_outputs=["other.tar"])
        with self.assertRaisesRegex(HandoffError, "replay"):
            self.verify(self.manifest(), consumed_manifest_ids=["build-output-1"])

    def test_handoff_rejects_oversized_and_duplicate_artifacts(self):
        m = self.manifest()
        m["artifacts"][0]["size_bytes"] = 16 * 1024 * 1024 + 1
        with self.assertRaisesRegex(HandoffError, "size"):
            self.verify(m)
        m = self.manifest()
        m["artifacts"].append(copy.deepcopy(m["artifacts"][0]))
        with self.assertRaisesRegex(HandoffError, "duplicated"):
            self.verify(m)

    def test_state_machine_rejects_unhashable_and_non_string_states(self):
        for current, target in (([], "running"), ("pending", {}), (None, "ready"), ("ready", 1)):
            with self.subTest(current=current, target=target), self.assertRaisesRegex(HandoffError, "unknown stage state"):
                transition(current, target)

    def test_state_machine_rejects_terminal_reentry_and_unsafe_retry(self):
        with self.assertRaises(HandoffError):
            transition("succeeded", "running")
        with self.assertRaisesRegex(HandoffError, "retry requires"):
            transition("failed", "ready", retry_safe=False, idempotency_key=None,
                       attempt=1, max_attempts=2)
        with self.assertRaisesRegex(HandoffError, "budget"):
            transition("failed", "ready", retry_safe=True, idempotency_key="k",
                       attempt=2, max_attempts=2)
        result = transition("failed", "ready", retry_safe=True, idempotency_key="k",
                            attempt=1, max_attempts=2)
        self.assertFalse(result["execution_performed"])

    def test_cancellation_is_a_proposal_and_does_not_claim_cleanup(self):
        result = cancel_chain({"build": "running", "test": "pending", "done": "succeeded"})
        self.assertEqual(result["stage_states"], {"build": "cancelled", "done": "succeeded", "test": "cancelled"})
        self.assertFalse(result["backend_cancellation_requested"])
        self.assertFalse(result["lease_cleanup_verified"])

    def test_cancellation_rejects_malformed_state_values(self):
        with self.assertRaisesRegex(HandoffError, "unknown stage state"):
            cancel_chain({"build": []})

    def test_checkpoint_integrity_and_identity_are_bound(self):
        cp = make_checkpoint(operation_id="op-1", source=SOURCE, plan_digest=PLAN,
                             completed_stages=["build"], pending_stages=["test"],
                             checkpoint_id="cp-1")
        self.assertTrue(verify_checkpoint(cp, operation_id="op-1", source=SOURCE,
                                          plan_digest=PLAN)["integrity_valid"])
        altered = copy.deepcopy(cp)
        altered["completed_stages"] = []
        with self.assertRaisesRegex(HandoffError, "integrity"):
            verify_checkpoint(altered, operation_id="op-1", source=SOURCE, plan_digest=PLAN)
        with self.assertRaisesRegex(HandoffError, "identity"):
            verify_checkpoint(cp, operation_id="other", source=SOURCE, plan_digest=PLAN)
        self.assertFalse(cp["resume_performed"])

    def test_checkpoint_metadata_is_excluded_from_digest_but_fail_closed(self):
        cp = make_checkpoint(operation_id="op-1", source=SOURCE, plan_digest=PLAN,
                             completed_stages=["build"], pending_stages=["test"],
                             checkpoint_id="cp-1")
        self.assertTrue(verify_checkpoint(cp, operation_id="op-1", source=SOURCE,
                                          plan_digest=PLAN)["integrity_valid"])
        tampered_flag = copy.deepcopy(cp)
        tampered_flag["resume_performed"] = True
        with self.assertRaisesRegex(HandoffError, "metadata"):
            verify_checkpoint(tampered_flag, operation_id="op-1", source=SOURCE,
                              plan_digest=PLAN)
        unexpected = copy.deepcopy(cp)
        unexpected["unbound_metadata"] = "ignored?"
        with self.assertRaisesRegex(HandoffError, "malformed"):
            verify_checkpoint(unexpected, operation_id="op-1", source=SOURCE,
                              plan_digest=PLAN)


if __name__ == "__main__":
    unittest.main()
