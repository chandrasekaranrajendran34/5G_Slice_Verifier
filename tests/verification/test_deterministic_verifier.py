import unittest

from slice_verifier.verification.deterministic_verifier import (
    verify_admission,
)


class DeterministicVerifierTests(unittest.TestCase):

    def setUp(self):
        self.request = {
            "request_id": "REQ-001",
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
            "capacity_snapshot_id": "CAP-001",
            "timestamp_s": 0.0,
            "network_id": "NETWORK-001",
            "total_bandwidth_mbps": 1000.0,
            "available_bandwidth_mbps": 800.0,
            "total_compute_vcpu": 128.0,
            "available_compute_vcpu": 100.0,
            "total_memory_gb": 512.0,
            "available_memory_gb": 400.0,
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
               capacity=None, policy=None):
        return verify_admission(
            self.request if request is None else request,
            self.allocation if allocation is None else allocation,
            self.capacity if capacity is None else capacity,
            self.policy if policy is None else policy,
        )

    def test_valid_admission(self):
        result = self.verify()
        self.assertTrue(result["verification_passed"])
        self.assertTrue(result["resource_feasibility"])
        self.assertTrue(result["sla_policy_compatibility"])

    def test_insufficient_bandwidth(self):
        capacity = dict(self.capacity)
        capacity["available_bandwidth_mbps"] = 40.0
        result = self.verify(capacity=capacity)
        self.assertFalse(result["resource_feasibility"])

    def test_insufficient_compute(self):
        capacity = dict(self.capacity)
        capacity["available_compute_vcpu"] = 2.0
        result = self.verify(capacity=capacity)
        self.assertFalse(result["resource_feasibility"])

    def test_insufficient_memory(self):
        capacity = dict(self.capacity)
        capacity["available_memory_gb"] = 4.0
        result = self.verify(capacity=capacity)
        self.assertFalse(result["resource_feasibility"])

    def test_sla_bandwidth_violation(self):
        allocation = dict(self.allocation)
        allocation["bandwidth_mbps"] = 30.0
        result = self.verify(allocation=allocation)
        self.assertFalse(result["sla_policy_compatibility"])

    def test_sla_compute_violation(self):
        allocation = dict(self.allocation)
        allocation["compute_vcpu"] = 9.0
        result = self.verify(allocation=allocation)
        self.assertFalse(result["sla_policy_compatibility"])

    def test_sla_memory_violation(self):
        allocation = dict(self.allocation)
        allocation["memory_gb"] = 17.0
        result = self.verify(allocation=allocation)
        self.assertFalse(result["sla_policy_compatibility"])

    def test_disallowed_isolation(self):
        request = dict(self.request)
        request["isolation_level"] = "strict"
        result = self.verify(request=request)
        self.assertFalse(result["sla_policy_compatibility"])

    def test_invalid_service_type_rejected(self):
        request = dict(self.request)
        request["service_type"] = "INVALID"
        with self.assertRaises(ValueError):
            self.verify(request=request)

    def test_missing_request_field_rejected(self):
        request = dict(self.request)
        del request["tenant_id"]
        with self.assertRaises(ValueError):
            self.verify(request=request)

    def test_invalid_allocation_rejected(self):
        allocation = dict(self.allocation)
        allocation["bandwidth_mbps"] = 0
        with self.assertRaises(ValueError):
            self.verify(allocation=allocation)

    def test_invalid_capacity_type_rejected(self):
        capacity = dict(self.capacity)
        capacity["available_compute_vcpu"] = "100"
        with self.assertRaises(ValueError):
            self.verify(capacity=capacity)

    def test_invalid_capacity_integrity(self):
        capacity = dict(self.capacity)
        capacity["available_bandwidth_mbps"] = 1200.0
        result = self.verify(capacity=capacity)
        self.assertFalse(result["resource_feasibility"])

    def test_performance_evidence_unavailable(self):
        result = self.verify()
        self.assertEqual(
            result["performance_evidence_status"],
            "unavailable",
        )

    def test_identical_inputs_produce_identical_results(self):
        first = self.verify()
        second = self.verify()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
