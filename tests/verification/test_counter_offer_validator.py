import unittest

from slice_verifier.negotiation.counter_offer_validator import (
    validate_counter_offer,
)


class CounterOfferValidatorTests(unittest.TestCase):

    def setUp(self):
        self.service_request = {
            "request_id": "REQ-001",
            "service_type": "eMBB",
            "bandwidth_mbps": 100.0,
            "compute_vcpu": 8.0,
            "memory_gb": 16.0,
            "latency_requirement_ms": 50.0,
            "reliability_requirement": 0.99,
            "isolation_level": "dedicated",
        }

        self.counter_offer = {
            "bandwidth_mbps": 90.0,
            "latency_requirement_ms": 55.0,
            "reliability_requirement": 0.99,
        }

        self.sla_policy = {
            "policy_id": "POL-001",
            "service_type": "eMBB",
            "minimum_bandwidth_mbps": 80.0,
            "maximum_latency_ms": 60.0,
            "minimum_reliability": 0.99,
            "maximum_compute_vcpu": 16.0,
            "maximum_memory_gb": 32.0,
            "allowed_isolation_levels": [
                "standard",
                "dedicated",
            ],
            "counter_offer_allowed": True,
            "maximum_latency_relaxation_percent": 20.0,
            "maximum_bandwidth_reduction_percent": 20.0,
        }

    def validate(self):
        return validate_counter_offer(
            self.service_request,
            self.counter_offer,
            self.sla_policy,
        )

    def test_valid_counter_offer(self):
        result = self.validate()

        self.assertTrue(result["counter_offer_permitted"])
        self.assertEqual(result["violated_constraints"], [])

    def test_counter_offer_not_permitted_by_policy(self):
        self.sla_policy["counter_offer_allowed"] = False

        result = self.validate()

        self.assertFalse(result["counter_offer_permitted"])
        self.assertIn(
            "COUNTER_OFFER_NOT_PERMITTED",
            result["violated_constraints"],
        )

    def test_bandwidth_reduction_limit_exceeded(self):
        self.counter_offer["bandwidth_mbps"] = 70.0

        result = self.validate()

        self.assertFalse(result["counter_offer_permitted"])
        self.assertIn(
            "MAXIMUM_BANDWIDTH_REDUCTION_EXCEEDED",
            result["violated_constraints"],
        )

    def test_bandwidth_policy_minimum_violated(self):
        self.counter_offer["bandwidth_mbps"] = 75.0

        result = self.validate()

        self.assertIn(
            "POLICY_MINIMUM_BANDWIDTH_VIOLATED",
            result["violated_constraints"],
        )

    def test_bandwidth_increase_rejected(self):
        self.counter_offer["bandwidth_mbps"] = 110.0

        result = self.validate()

        self.assertIn(
            "COUNTER_OFFER_INCREASES_BANDWIDTH",
            result["violated_constraints"],
        )

    def test_latency_relaxation_limit_exceeded(self):
        self.counter_offer["latency_requirement_ms"] = 61.0

        result = self.validate()

        self.assertFalse(result["counter_offer_permitted"])
        self.assertIn(
            "MAXIMUM_LATENCY_RELAXATION_EXCEEDED",
            result["violated_constraints"],
        )

    def test_latency_policy_maximum_exceeded(self):
        self.counter_offer["latency_requirement_ms"] = 65.0

        result = self.validate()

        self.assertIn(
            "POLICY_MAXIMUM_LATENCY_EXCEEDED",
            result["violated_constraints"],
        )

    def test_reliability_reduction_rejected(self):
        self.counter_offer["reliability_requirement"] = 0.98

        result = self.validate()

        self.assertIn(
            "COUNTER_OFFER_REDUCES_RELIABILITY",
            result["violated_constraints"],
        )

    def test_reliability_below_policy_minimum(self):
        self.service_request["reliability_requirement"] = 0.98
        self.counter_offer["reliability_requirement"] = 0.98

        result = self.validate()

        self.assertIn(
            "POLICY_MINIMUM_RELIABILITY_VIOLATED",
            result["violated_constraints"],
        )

    def test_service_type_mismatch(self):
        self.sla_policy["service_type"] = "URLLC"

        result = self.validate()

        self.assertIn(
            "SERVICE_TYPE_POLICY_MISMATCH",
            result["violated_constraints"],
        )

    def test_compute_policy_limit_exceeded(self):
        self.service_request["compute_vcpu"] = 20.0

        result = self.validate()

        self.assertIn(
            "POLICY_MAXIMUM_COMPUTE_EXCEEDED",
            result["violated_constraints"],
        )

    def test_memory_policy_limit_exceeded(self):
        self.service_request["memory_gb"] = 40.0

        result = self.validate()

        self.assertIn(
            "POLICY_MAXIMUM_MEMORY_EXCEEDED",
            result["violated_constraints"],
        )

    def test_isolation_policy_violation(self):
        self.service_request["isolation_level"] = "strict"

        result = self.validate()

        self.assertIn(
            "ISOLATION_LEVEL_NOT_ALLOWED",
            result["violated_constraints"],
        )

    def test_non_finite_offer_rejected(self):
        self.counter_offer["bandwidth_mbps"] = float("nan")

        with self.assertRaises(ValueError):
            self.validate()

    def test_boolean_numeric_value_rejected(self):
        self.counter_offer["bandwidth_mbps"] = True

        with self.assertRaises(ValueError):
            self.validate()

    def test_invalid_tolerance_rejected(self):
        with self.assertRaises(ValueError):
            validate_counter_offer(
                self.service_request,
                self.counter_offer,
                self.sla_policy,
                tolerance=float("inf"),
            )

    def test_percentage_calculations(self):
        result = self.validate()

        self.assertAlmostEqual(
            result["bandwidth_reduction_percent"],
            10.0,
        )
        self.assertAlmostEqual(
            result["latency_relaxation_percent"],
            10.0,
        )

    def test_tighter_latency_is_not_relaxation(self):
        self.counter_offer["latency_requirement_ms"] = 45.0

        result = self.validate()

        self.assertEqual(
            result["latency_relaxation_percent"],
            0.0,
        )

    def test_exact_bandwidth_limit_accepted(self):
        self.counter_offer["bandwidth_mbps"] = 80.0

        result = self.validate()

        self.assertTrue(
            result["checks"]["bandwidth_reduction_limit"]
        )

    def test_exact_latency_limit_accepted(self):
        self.counter_offer["latency_requirement_ms"] = 60.0

        result = self.validate()

        self.assertTrue(
            result["checks"]["latency_relaxation_limit"]
        )


if __name__ == "__main__":
    unittest.main()
