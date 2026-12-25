import copy
import unittest

from slice_verifier.experiments.decision_adapter import (
    adapt_simulator_decision,
)


def make_decision(
    outcome="admitted",
    verification_passed=True,
):
    return {
        "seed": 42,
        "policy_name": "test_policy",
        "capacity_regime": "normal",
        "request_id": "REQ-001",
        "tenant_id": "TENANT-001",
        "arrival_time_s": 10.0,
        "service_type": "eMBB",
        "admission_outcome": outcome,
        "verification_passed": verification_passed,
        "verification_reason": "Test verification result.",
        "resource_feasibility": True,
        "sla_policy_compatibility": True,
        "performance_evidence_status": "unavailable",
        "violated_constraints": [],
        "proposed_allocation": {
            "bandwidth_mbps": 40.0,
            "compute_vcpu": 4.0,
            "memory_gb": 8.0,
        },
        "reservation_id": "test_policy-REQ-001",
    }


class TestDecisionAdapter(unittest.TestCase):

    def adapt(self, decision, **overrides):
        arguments = {
            "experiment_id": "E1",
            "method_id": "A1",
            "decision_id": "DEC-001",
            "verifier_enabled": True,
            "decision_latency_ms": 12.5,
            "timestamp_s": 10.25,
        }
        arguments.update(overrides)

        return adapt_simulator_decision(decision, **arguments)

    def test_admitted_decision(self):
        record = self.adapt(make_decision())

        self.assertEqual(record["decision"], "admit")
        self.assertTrue(record["verifier_enabled"])
        self.assertTrue(record["verifier_passed"])
        self.assertEqual(record["request_id"], "REQ-001")

    def test_rejected_decision(self):
        decision = make_decision(
            outcome="rejected",
            verification_passed=False,
        )

        record = self.adapt(decision)

        self.assertEqual(record["decision"], "reject")
        self.assertFalse(record["verifier_passed"])

    def test_policy_declined_decision_preserves_source_outcome(self):
        decision = make_decision(
            outcome="policy_declined",
            verification_passed=None,
        )

        record = self.adapt(decision)

        self.assertEqual(record["decision"], "reject")
        self.assertIn(
            "policy_declined",
            record["decision_reason"],
        )

    def test_disabled_verifier_uses_null_result(self):
        record = self.adapt(
            make_decision(),
            experiment_id="E3",
            method_id="A2",
            verifier_enabled=False,
        )

        self.assertFalse(record["verifier_enabled"])
        self.assertIsNone(record["verifier_passed"])

    def test_original_decision_is_not_modified(self):
        decision = make_decision()
        original = copy.deepcopy(decision)

        self.adapt(decision)

        self.assertEqual(decision, original)

    def test_counter_offer_is_preserved(self):
        offer = {
            "bandwidth_mbps": 35.0,
            "latency_requirement_ms": 90.0,
            "reliability_requirement": 0.99,
        }

        record = self.adapt(
            make_decision(),
            experiment_id="E4",
            method_id="D1",
            counter_offer=offer,
        )

        self.assertEqual(record["decision"], "admit")
        self.assertEqual(record["counter_offer"], offer)

    def test_invalid_experiment_id_is_rejected(self):
        with self.assertRaises(ValueError):
            self.adapt(
                make_decision(),
                experiment_id="E6",
            )

    def test_invalid_decision_latency_is_rejected(self):
        with self.assertRaises(ValueError):
            self.adapt(
                make_decision(),
                decision_latency_ms=-1,
            )

    def test_missing_request_id_is_rejected(self):
        decision = make_decision()
        del decision["request_id"]

        with self.assertRaises(ValueError):
            self.adapt(decision)

    def test_duplicate_violations_are_rejected(self):
        decision = make_decision()
        decision["violated_constraints"] = [
            "insufficient_bandwidth",
            "insufficient_bandwidth",
        ]

        with self.assertRaises(ValueError):
            self.adapt(decision)

    def test_unsupported_outcome_is_rejected(self):
        decision = make_decision(outcome="counter_offer")

        with self.assertRaises(ValueError):
            self.adapt(decision)


if __name__ == "__main__":
    unittest.main()
