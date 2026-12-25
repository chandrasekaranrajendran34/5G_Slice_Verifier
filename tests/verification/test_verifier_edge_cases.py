import unittest

from slice_verifier.verification.deterministic_verifier import (
    verify_admission,
)


class VerifierEdgeCaseTests(unittest.TestCase):

    def setUp(self):
        self.request = {
            "request_id": "REQ-EDGE-001",
            "tenant_id": "TENANT-001",
            "arrival_time_s": 10.0,
            "service_type": "eMBB",
            "bandwidth_mbps": 50.0,
            "compute_vcpu": 4.0,
            "memory_gb": 8.0,
            "latency_requirement_ms": 50.0,
            "reliability_requirement": 0.995,
            "priority": 3,
            "duration_s": 600.0,
            "isolation_level": "standard",
        }

        self.allocation = {
            "bandwidth_mbps": 50.0,
            "compute_vcpu": 4.0,
            "memory_gb": 8.0,
        }

        self.capacity = {
            "capacity_snapshot_id": "CAP-EDGE-001",
            "timestamp_s": 0.0,
            "network_id": "NETWORK-001",
            "total_bandwidth_mbps": 1000.0,
            "available_bandwidth_mbps": 100.0,
            "total_compute_vcpu": 128.0,
            "available_compute_vcpu": 10.0,
            "total_memory_gb": 512.0,
            "available_memory_gb": 20.0,
            "baseline_latency_ms": 10.0,
            "capacity_status": "normal",
        }

        self.policy = {
            "policy_id": "SLA-EMBB-001",
            "service_type": "eMBB",
            "minimum_bandwidth_mbps": 40.0,
            "maximum_latency_ms": 100.0,
            "minimum_reliability": 0.99,
            "maximum_compute_vcpu": 8.0,
            "maximum_memory_gb": 16.0,
            "allowed_isolation_levels": ["standard", "dedicated"],
            "counter_offer_allowed": True,
            "maximum_latency_relaxation_percent": 10.0,
            "maximum_bandwidth_reduction_percent": 20.0,
        }

    def verify(self, request=None, allocation=None,
               capacity=None, policy=None, tolerance=1e-9):
        return verify_admission(
            self.request if request is None else request,
            self.allocation if allocation is None else allocation,
            self.capacity if capacity is None else capacity,
            self.policy if policy is None else policy,
            tolerance=tolerance,
        )

    def test_allocation_exactly_equals_available_capacity(self):
        allocation = {
            "bandwidth_mbps": 100.0,
            "compute_vcpu": 8.0,
            "memory_gb": 16.0,
        }
        result = self.verify(allocation=allocation)
        self.assertTrue(result["resource_feasibility"])
        self.assertTrue(result["verification_passed"])

    def test_nan_allocation_rejected(self):
        allocation = dict(self.allocation)
        allocation["bandwidth_mbps"] = float("nan")
        with self.assertRaises(ValueError):
            self.verify(allocation=allocation)

    def test_infinite_allocation_rejected(self):
        allocation = dict(self.allocation)
        allocation["bandwidth_mbps"] = float("inf")
        with self.assertRaises(ValueError):
            self.verify(allocation=allocation)

    def test_boolean_allocation_rejected(self):
        allocation = dict(self.allocation)
        allocation["compute_vcpu"] = True
        with self.assertRaises(ValueError):
            self.verify(allocation=allocation)

    def test_capacity_above_total_rejected(self):
        capacity = dict(self.capacity)
        capacity["available_bandwidth_mbps"] = 1200.0
        result = self.verify(capacity=capacity)
        self.assertFalse(result["resource_feasibility"])
        self.assertIn(
            "BANDWIDTH_CAPACITY_INVALID",
            result["violated_constraints"],
        )

    def test_negative_tolerance_rejected(self):
        with self.assertRaises(ValueError):
            self.verify(tolerance=-1e-9)

    def test_nan_tolerance_rejected(self):
        with self.assertRaises(ValueError):
            self.verify(tolerance=float("nan"))

    def test_boolean_tolerance_rejected(self):
        with self.assertRaises(ValueError):
            self.verify(tolerance=True)

    def test_zero_tolerance_accepted(self):
        result = self.verify(tolerance=0.0)
        self.assertTrue(result["verification_passed"])
        self.assertEqual(result["tolerance"], 0.0)

    def test_multiple_invalid_request_fields_reported(self):
        request = dict(self.request)
        del request["tenant_id"]
        request["service_type"] = "INVALID"

        with self.assertRaises(ValueError) as context:
            self.verify(request=request)

        message = str(context.exception)
        self.assertIn("tenant_id", message)
        self.assertIn("service_type", message)

    def test_boolean_capacity_value_rejected(self):
        capacity = dict(self.capacity)
        capacity["available_compute_vcpu"] = True
        with self.assertRaises(ValueError):
            self.verify(capacity=capacity)


if __name__ == "__main__":
    unittest.main()
