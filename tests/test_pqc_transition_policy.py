import unittest
from pathlib import Path


class PqcTransitionPolicyTests(unittest.TestCase):
    def test_policy_is_read_only_and_requires_human_approval(self):
        doc = Path("DOCS/pqc-transition-readiness.md").read_text(encoding="utf-8")
        self.assertIn("Default to offline/read-only inventory", doc)
        self.assertIn("without separate explicit authorization", doc)
        self.assertIn("FSA #1011 remains authoritative", doc)

    def test_nist_standards_are_distinguished(self):
        doc = Path("DOCS/pqc-transition-readiness.md").read_text(encoding="utf-8")
        for marker in ("FIPS 203", "FIPS 204", "FIPS 205", "ML-KEM", "ML-DSA", "SLH-DSA"):
            with self.subTest(marker=marker):
                self.assertIn(marker, doc)

    def test_browser_policy_is_not_overgeneralized(self):
        doc = Path("DOCS/pqc-transition-readiness.md").read_text(encoding="utf-8")
        self.assertIn("Do not conflate CA public-key policy", doc)
        self.assertIn("Mozilla's precise enforcement date must be verified", doc)
        self.assertIn("not publicly established", doc)


if __name__ == "__main__":
    unittest.main()
