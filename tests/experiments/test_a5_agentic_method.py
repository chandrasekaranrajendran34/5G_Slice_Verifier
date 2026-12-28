import unittest

from slice_verifier.experiments.a5_agentic_method import A5AgenticMethod


class StubCoordinator:
    def __init__(self, result):
        self.result = result
        self.received = None

    def coordinate(self, **kwargs):
        self.received = kwargs
        return self.result


class A5AgenticMethodTests(unittest.TestCase):

    def setUp(self):
        self.request = {
            "request_id": "REQ-001",
            "arrival_time_s": 12.5,
        }
        self.capacity = {"capacity_snapshot_id": "CAP-001"}
        self.policy = {"policy_id": "SLA-001"}

    def run_adapter(self, final_decision):
        coordinator = StubCoordinator({
            "final_decision": final_decision,
            "verification_passed": True,
            "negotiation": None,
            "reconsiderations": 0,
            "resource_reservation_performed": False,
            "performance_evidence_status": "unavailable",
        })

        method = A5AgenticMethod(coordinator=coordinator)
        result = method(
            self.request,
            self.capacity,
            self.policy,
            "normal",
            42,
        )
        return result, coordinator

    def test_admit_mapping(self):
        result, _ = self.run_adapter("admit")
        self.assertEqual(result["decision"], "admit")
        self.assertEqual(result["final_decision"], "admit")

    def test_reject_mapping(self):
        result, _ = self.run_adapter("reject")
        self.assertEqual(result["decision"], "reject")

    def test_pending_maps_to_counter_offer(self):
        result, _ = self.run_adapter("pending")
        self.assertEqual(result["decision"], "counter_offer")
        self.assertEqual(result["final_decision"], "pending")

    def test_counter_offer_mapping(self):
        result, _ = self.run_adapter("counter_offer")
        self.assertEqual(result["decision"], "counter_offer")

    def test_request_id_is_preserved(self):
        result, _ = self.run_adapter("admit")
        self.assertEqual(result["request_id"], "REQ-001")

    def test_nested_verification_evidence_is_propagated(self):
        coordinator = StubCoordinator({
            "final_decision": "admit",
            "verification_passed": True,
            "verification": {
                "verification_passed": True,
                "verification_result": {
                    "verification_passed": True,
                    "resource_feasibility": True,
                    "sla_policy_compatibility": True,
                    "checks": {
                        "resource": {"bandwidth": True},
                        "sla": {"service_type": True},
                    },
                    "violated_constraints": [],
                    "performance_evidence_status": "unavailable",
                },
            },
            "performance_evidence_status": "unavailable",
        })
        result = A5AgenticMethod(coordinator=coordinator)(
            self.request, self.capacity, self.policy, "normal", 42
        )

        self.assertTrue(result["verification_passed"])
        self.assertTrue(result["resource_feasibility"])
        self.assertTrue(result["sla_policy_compatibility"])
        self.assertEqual(result["verification_evidence_status"], "available")
        self.assertEqual(result["resource_checks"], {"bandwidth": True})
        self.assertEqual(result["sla_policy_checks"], {"service_type": True})
        self.assertEqual(result["violated_constraints"], [])
        self.assertEqual(result["performance_evidence_status"], "unavailable")

    def test_missing_nested_verification_is_not_inferred(self):
        result, _ = self.run_adapter("admit")

        self.assertIsNone(result["verification_passed"])
        self.assertIsNone(result["resource_feasibility"])
        self.assertIsNone(result["sla_policy_compatibility"])
        self.assertEqual(result["verification_evidence_status"], "unavailable")
        self.assertTrue(result["coordinator_verification_passed"])

    def test_latency_is_nonnegative(self):
        result, _ = self.run_adapter("admit")
        self.assertGreaterEqual(result["decision_latency_ms"], 0.0)

    def test_coordinator_receives_required_context(self):
        _, coordinator = self.run_adapter("admit")
        received = coordinator.received

        self.assertEqual(received["service_request"], self.request)
        self.assertEqual(received["sla_policy"], self.policy)
        self.assertEqual(
            received["capacity_snapshot"], self.capacity
        )
        self.assertEqual(received["context"].request_id, "REQ-001")
        self.assertEqual(received["event_timestamp_s"], 12.5)

    def test_invalid_coordinator_result_type(self):
        method = A5AgenticMethod(
            coordinator=StubCoordinator(["invalid"])
        )
        with self.assertRaises(TypeError):
            method(
                self.request, self.capacity, self.policy, "normal", 42
            )

    def test_unknown_final_decision(self):
        method = A5AgenticMethod(
            coordinator=StubCoordinator({
                "final_decision": "unknown"
            })
        )
        with self.assertRaises(ValueError):
            method(
                self.request, self.capacity, self.policy, "normal", 42
            )


if __name__ == "__main__":
    unittest.main()
