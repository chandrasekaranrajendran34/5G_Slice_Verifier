import unittest
from unittest.mock import Mock, patch

from slice_verifier.experiments.e4_method_registry import (
    build_e4_method_registry,
)


class TestE4SlaRenegotiation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib
        module = importlib.import_module(
            "tests.experiments.test_e2_b2_negotiation"
        )
        fixture = module.TestE2B2Negotiation()
        fixture.setUp()
        import copy
        cls.item = copy.deepcopy(fixture.item)
        cls.item["sla_policy"]["counter_offer_allowed"] = True
        cls.offer = dict(fixture.offer)

    def make_method(self, arm, offer=None):
        method = build_e4_method_registry()[arm]()
        c = method.components
        c["analyst"] = Mock()
        c["analyst"].analyse.return_value = {"intent_summary": "E4 test"}
        c["resource"] = Mock()
        c["resource"].assess.return_value = {
            "feasible": True, "requested_allocation": {}
        }
        c["admission"] = Mock()
        c["negotiation_agent"] = Mock()
        c["negotiation_agent"].propose.return_value = {
            "decision": "counter_offer",
            "counter_offer": dict(offer or self.offer),
            "reason": "Controlled negotiation test",
        }
        c["admission"].propose.return_value = {
            "decision": "counter_offer",
            "reason": "Controlled test",
            "counter_offer": dict(offer or self.offer),
        }
        return method

    def test_registry_has_both_arms(self):
        self.assertEqual(set(build_e4_method_registry()), {"D1", "D2"})

    def test_d1_rejects_without_negotiating(self):
        method = self.make_method("D1")
        result = method(self.item)
        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(result["negotiation"]["status"], "disabled")
        method.components["negotiation_agent"].propose.assert_not_called()

    def test_d2_pending_offer(self):
        method = self.make_method("D2")
        result = method(dict(self.item, tenant_response="pending"))
        self.assertEqual(result["final_decision"], "counter_offer")
        self.assertEqual(result["negotiation"]["status"], "pending")
        method.components["negotiation_agent"].propose.assert_called_once()

    def test_d2_rejected_offer(self):
        method = self.make_method("D2")
        result = method(dict(self.item, tenant_response="rejected"))
        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(result["negotiation"]["status"], "rejected")

    def test_d2_accepted_offer_is_reverified(self):
        method = self.make_method("D2")
        item = dict(self.item, tenant_response="accepted")
        with patch(
            "slice_verifier.experiments.e4_method_registry._verify",
            return_value={"verification_passed": True},
        ) as verifier:
            result = method(item)
        self.assertEqual(result["final_decision"], "admit")
        self.assertEqual(result["negotiation"]["status"], "accepted")
        self.assertEqual(method.components["resource"].assess.call_count, 2)
        verifier.assert_called_once()

    def test_invalid_offer_fails_closed(self):
        offer = dict(self.offer)
        offer["bandwidth_mbps"] = -1
        method = self.make_method("D2", offer)
        result = method(self.item)
        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(result["negotiation"]["status"], "invalid")

    def test_sla_prohibited_offer_fails_closed(self):
        item = dict(self.item)
        item["sla_policy"] = dict(self.item["sla_policy"])
        item["sla_policy"]["counter_offer_allowed"] = False
        method = self.make_method("D2")
        result = method(item)
        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(result["negotiation"]["status"], "invalid")

    def test_no_resource_reservation(self):
        for arm in ("D1", "D2"):
            method = self.make_method(arm)
            result = method(self.item)
            self.assertFalse(result["resource_reservation_performed"])

    def test_no_counter_offer_path_reserves_resources(self):
        import copy

        for response, allowed in (
            ("pending", True),
            ("accepted", True),
            ("rejected", True),
            ("accepted", False),
        ):
            with self.subTest(response=response, allowed=allowed):
                item = copy.deepcopy(self.item)
                item["sla_policy"]["counter_offer_allowed"] = allowed
                item["tenant_response"] = response

                for arm in ("D1", "D2"):
                    method = self.make_method(arm)
                    with patch(
                        "slice_verifier.experiments.e4_method_registry._verify",
                        return_value={"verification_passed": True},
                    ):
                        result = method(item)
                    self.assertFalse(
                        result["resource_reservation_performed"]
                    )

    def test_resource_feasible_assessor_schema_is_accepted(self):
        method = self.make_method("D2")
        method.components["resource"].assess.side_effect = [
            {
                "assessment_status": "feasible",
                "resource_feasible": True,
                "requested_allocation": {},
            },
            {
                "assessment_status": "feasible",
                "resource_feasible": True,
                "requested_allocation": {},
            },
        ]

        item = dict(self.item, tenant_response="accepted")
        with patch(
            "slice_verifier.experiments.e4_method_registry._verify",
            return_value={"verification_passed": True},
        ) as verifier:
            result = method(item)

        self.assertEqual(result["final_decision"], "admit")
        verifier.assert_called_once()

    def test_infeasible_revised_capacity_rejects(self):
        method = self.make_method("D2")
        method.components["resource"].assess.side_effect = [
            {"feasible": True, "requested_allocation": {}},
            {"feasible": False, "requested_allocation": {}},
        ]
        with patch(
            "slice_verifier.experiments.e4_method_registry._verify"
        ) as verifier:
            result = method(dict(self.item, tenant_response="accepted"))
        self.assertEqual(result["final_decision"], "reject")
        verifier.assert_not_called()



    def test_provider_usage_isolated_between_requests(self):
        for arm_id in ("D1", "D2"):
            with self.subTest(arm=arm_id):
                method = build_e4_method_registry()[arm_id]()

                first = method(self.item)
                second = method(self.item)

                self.assertGreater(first["usage"]["llm_calls"], 0)
                self.assertGreater(first["usage"]["total_tokens"], 0)
                self.assertEqual(second["usage"], first["usage"])

if __name__ == "__main__":
    unittest.main()
