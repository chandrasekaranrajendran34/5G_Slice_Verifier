import unittest
from unittest.mock import Mock, patch

from tests.experiments.test_e2_b2_negotiation import TestE2B2Negotiation
from slice_verifier.experiments.e3_method_registry import (
    build_e3_method_registry,
)


class TestE3VerifierAblation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = TestE2B2Negotiation()
        fixture.setUp()
        cls.item = fixture.item

    def make_method(self, arm):
        method = build_e3_method_registry()[arm]()
        method.components["resource"] = Mock()
        method.components["resource"].assess.return_value = {
            "feasible": True,
            "requested_allocation": {
                "bandwidth_mbps": self.item["request"]["bandwidth_mbps"],
                "compute_vcpu": self.item["request"]["compute_vcpu"],
                "memory_gb": self.item["request"]["memory_gb"],
            },
        }
        method.components["admission"] = Mock()
        method.components["admission"].propose.return_value = {
            "decision": "admit",
            "reason": "Controlled test admission",
        }
        return method

    def test_c1_bypasses_verifier(self):
        method = self.make_method("C1")
        with patch(
            "slice_verifier.experiments.e3_method_registry._verify"
        ) as verifier:
            result = method(self.item)
        verifier.assert_not_called()
        self.assertEqual(result["final_decision"], "admit")

    def test_c2_invokes_verifier(self):
        method = self.make_method("C2")
        with patch(
            "slice_verifier.experiments.e3_method_registry._verify",
            return_value={"verification_passed": True},
        ) as verifier:
            method(self.item)
        verifier.assert_called_once()

    def test_c2_admits_when_verification_passes(self):
        method = self.make_method("C2")
        with patch(
            "slice_verifier.experiments.e3_method_registry._verify",
            return_value={"verification_passed": True},
        ):
            result = method(self.item)
        self.assertEqual(result["final_decision"], "admit")
        self.assertTrue(result["verification_passed"])

    def test_c2_rejects_when_verification_fails(self):
        method = self.make_method("C2")
        with patch(
            "slice_verifier.experiments.e3_method_registry._verify",
            return_value={"verification_passed": False},
        ):
            result = method(self.item)
        self.assertEqual(result["final_decision"], "reject")
        self.assertFalse(result["verification_passed"])

    def test_both_arms_do_not_reserve_resources(self):
        for arm in ("C1", "C2"):
            method = self.make_method(arm)
            with patch(
                "slice_verifier.experiments.e3_method_registry._verify",
                return_value={"verification_passed": True},
            ):
                result = method(self.item)
            self.assertFalse(result["resource_reservation_performed"])



    def test_provider_usage_isolated_between_requests(self):
        for arm_id in ("C1", "C2"):
            with self.subTest(arm=arm_id):
                method = build_e3_method_registry()[arm_id]()

                first = method(self.item)
                second = method(self.item)

                self.assertGreater(first["usage"]["llm_calls"], 0)
                self.assertGreater(first["usage"]["total_tokens"], 0)
                self.assertEqual(second["usage"], first["usage"])

if __name__ == "__main__":
    unittest.main()
