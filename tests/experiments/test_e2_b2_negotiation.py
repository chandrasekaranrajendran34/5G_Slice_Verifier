import copy
import unittest
from unittest.mock import patch

from tests.experiments.test_e2_method_registry import TestE2MethodRegistry


class TestE2B2Negotiation(unittest.TestCase):

    def setUp(self):
        fixture = TestE2MethodRegistry()
        fixture.setUpClass()
        fixture.setUp()

        self.item = copy.deepcopy(fixture.item)
        self.method = fixture.registry["B2"]()
        self.components = self.method.components

        request = self.item["request"]
        self.offer = {
            "bandwidth_mbps": request["bandwidth_mbps"],
            "compute_vcpu": request["compute_vcpu"],
            "memory_gb": request["memory_gb"],
            "latency_requirement_ms": request["latency_requirement_ms"],
            "reliability_requirement": request["reliability_requirement"],
            "isolation_level": request["isolation_level"],
        }

    def _force_counter_offer(self):
        proposal = {
            "decision": "counter_offer",
            "reason": "Controlled B2 lifecycle test",
            "counter_offer": self.offer,
        }
        admission_patch = patch.object(
            self.components["admission"],
            "propose",
            return_value=proposal,
        )
        negotiation_patch = patch.object(
            self.components["negotiation_agent"],
            "propose",
            return_value=proposal,
        )
        return admission_patch, negotiation_patch

    def _enable_counter_offers(self):
        self.item["sla_policy"]["counter_offer_allowed"] = True

    def test_pending_valid_counter_offer_is_not_verified(self):
        self._enable_counter_offers()
        admission_patch, negotiation_patch = self._force_counter_offer()

        with admission_patch, negotiation_patch, patch(
            "slice_verifier.experiments.e2_method_registry._verify"
        ) as verify:
            result = self.method(self.item, tenant_response="pending")

        self.assertEqual(result["final_decision"], "counter_offer")
        self.assertTrue(result["negotiation"]["validation_passed"])
        self.assertIsNone(result["verification_passed"])
        self.assertIsNone(result["verification_result"])
        verify.assert_not_called()

    def test_accepted_valid_counter_offer_reaches_verifier(self):
        self._enable_counter_offers()
        admission_patch, negotiation_patch = self._force_counter_offer()

        with admission_patch, negotiation_patch:
            result = self.method(self.item, tenant_response="accepted")

        self.assertTrue(result["negotiation"]["validation_passed"])
        self.assertIn(result["final_decision"], ("admit", "reject"))
        self.assertIsNotNone(result["verification_result"])
        self.assertIsInstance(result["verification_passed"], bool)

    def test_rejected_valid_counter_offer_is_not_verified(self):
        self._enable_counter_offers()
        admission_patch, negotiation_patch = self._force_counter_offer()

        with admission_patch, negotiation_patch, patch(
            "slice_verifier.experiments.e2_method_registry._verify"
        ) as verify:
            result = self.method(self.item, tenant_response="rejected")

        self.assertEqual(result["final_decision"], "reject")
        self.assertTrue(result["negotiation"]["validation_passed"])
        self.assertIsNone(result["verification_passed"])
        verify.assert_not_called()

    def test_sla_prohibited_counter_offer_fails_closed(self):
        self.item["sla_policy"]["counter_offer_allowed"] = False
        admission_patch, negotiation_patch = self._force_counter_offer()

        with admission_patch, negotiation_patch, patch(
            "slice_verifier.experiments.e2_method_registry._verify"
        ) as verify:
            result = self.method(self.item, tenant_response="accepted")

        self.assertEqual(result["final_decision"], "reject")
        self.assertFalse(result["negotiation"]["validation_passed"])
        self.assertIsNone(result["verification_passed"])
        verify.assert_not_called()

    def test_invalid_counter_offer_fails_closed(self):
        self._enable_counter_offers()
        self.offer["compute_vcpu"] = (
            self.item["sla_policy"]["maximum_compute_vcpu"] + 100
        )
        admission_patch, negotiation_patch = self._force_counter_offer()

        with admission_patch, negotiation_patch, patch(
            "slice_verifier.experiments.e2_method_registry._verify"
        ) as verify:
            result = self.method(self.item, tenant_response="accepted")

        self.assertEqual(result["final_decision"], "reject")
        self.assertFalse(result["negotiation"]["validation_passed"])
        self.assertIsNone(result["verification_passed"])
        verify.assert_not_called()

    def test_no_counter_offer_path_reserves_resources(self):
        for response, allowed in (
            ("pending", True),
            ("accepted", True),
            ("rejected", True),
            ("accepted", False),
        ):
            with self.subTest(response=response, allowed=allowed):
                item = copy.deepcopy(self.item)
                item["sla_policy"]["counter_offer_allowed"] = allowed
                self.item = item

                admission_patch, negotiation_patch = self._force_counter_offer()
                with admission_patch, negotiation_patch:
                    result = self.method(item, tenant_response=response)

                self.assertFalse(result["resource_reservation_performed"])


if __name__ == "__main__":
    unittest.main()
