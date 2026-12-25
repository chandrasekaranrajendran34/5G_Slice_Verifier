import unittest

from slice_verifier.agents.counter_offer_validator import (
    CounterOfferValidator,
)


class TestCounterOfferValidator(unittest.TestCase):

    def setUp(self):
        self.validator = CounterOfferValidator()
        self.request = {
            "bandwidth_mbps": 100,
            "compute_vcpu": 8,
            "memory_gb": 16,
            "latency_requirement_ms": 20,
            "reliability_requirement": 0.99,
            "isolation_level": "standard",
        }
        self.policy = {
            "minimum_bandwidth_mbps": 70,
            "maximum_bandwidth_reduction_percent": 20,
            "maximum_compute_vcpu": 16,
            "maximum_memory_gb": 32,
            "maximum_latency_relaxation_percent": 10,
            "minimum_reliability": 0.99,
            "allowed_isolation_levels": ["standard"],
        }
        self.offer = {
            "bandwidth_mbps": 80,
            "compute_vcpu": 8,
            "memory_gb": 16,
            "latency_requirement_ms": 21,
            "reliability_requirement": 0.99,
            "isolation_level": "standard",
        }

    def test_valid_offer(self):
        self.assertTrue(
            self.validator.validate(
                self.request, self.policy, self.offer
            )["valid"]
        )

    def test_bandwidth_reduction_rejected(self):
        self.offer["bandwidth_mbps"] = 60
        self.assertFalse(
            self.validator.validate(
                self.request, self.policy, self.offer
            )["valid"]
        )

    def test_compute_limit_rejected(self):
        self.offer["compute_vcpu"] = 20
        self.assertFalse(
            self.validator.validate(
                self.request, self.policy, self.offer
            )["valid"]
        )

    def test_memory_limit_rejected(self):
        self.offer["memory_gb"] = 40
        self.assertFalse(
            self.validator.validate(
                self.request, self.policy, self.offer
            )["valid"]
        )

    def test_latency_relaxation_rejected(self):
        self.offer["latency_requirement_ms"] = 25
        self.assertFalse(
            self.validator.validate(
                self.request, self.policy, self.offer
            )["valid"]
        )

    def test_reliability_rejected(self):
        self.offer["reliability_requirement"] = 0.95
        self.assertFalse(
            self.validator.validate(
                self.request, self.policy, self.offer
            )["valid"]
        )

    def test_isolation_rejected(self):
        self.offer["isolation_level"] = "dedicated"
        self.assertFalse(
            self.validator.validate(
                self.request, self.policy, self.offer
            )["valid"]
        )


    def test_counter_offer_prohibited_by_policy(self):
        request = {
            "bandwidth_mbps": 100,
            "compute_vcpu": 12,
            "memory_gb": 24,
            "latency_requirement_ms": 20,
            "reliability_requirement": 0.99,
            "isolation_level": "standard",
        }
        policy = {
            "counter_offer_allowed": False,
            "maximum_bandwidth_reduction_percent": 30,
            "minimum_bandwidth_mbps": 50,
            "maximum_compute_vcpu": 16,
            "maximum_memory_gb": 32,
            "maximum_latency_relaxation_percent": 20,
            "minimum_reliability": 0.98,
            "allowed_isolation_levels": ["standard"],
        }
        offer = {
            "bandwidth_mbps": 80,
            "compute_vcpu": 8,
            "memory_gb": 16,
            "latency_requirement_ms": 21,
            "reliability_requirement": 0.99,
            "isolation_level": "standard",
        }

        result = self.validator.validate(request, policy, offer)

        self.assertFalse(result["valid"])
        self.assertTrue(
            any("prohibited" in error.lower() for error in result["errors"])
        )

if __name__ == "__main__":
    unittest.main()
