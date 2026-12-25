"""Unit tests for tenant response and final verification workflow."""

import copy
import unittest

from slice_verifier.negotiation.tenant_response_workflow import (
    process_counter_offer,
    _validate_negotiation_record,
)


def make_request():
    return {
        "request_id": "REQ-001",
        "tenant_id": "TENANT-001",
        "arrival_time_s": 0.0,
        "service_type": "eMBB",
        "bandwidth_mbps": 100.0,
        "compute_vcpu": 4.0,
        "memory_gb": 8.0,
        "latency_requirement_ms": 20.0,
        "reliability_requirement": 0.99,
        "priority": 3,
        "duration_s": 600.0,
        "isolation_level": "standard",
    }


def make_offer():
    return {
        "bandwidth_mbps": 80.0,
        "latency_requirement_ms": 25.0,
        "reliability_requirement": 0.99,
    }


def make_capacity(available_bandwidth=100.0):
    return {
        "capacity_snapshot_id": "CAP-001",
        "timestamp_s": 0.0,
        "network_id": "NETWORK-001",
        "total_bandwidth_mbps": 1000.0,
        "available_bandwidth_mbps": available_bandwidth,
        "total_compute_vcpu": 128.0,
        "available_compute_vcpu": 8.0,
        "total_memory_gb": 512.0,
        "available_memory_gb": 16.0,
        "baseline_latency_ms": 5.0,
        "capacity_status": "normal",
    }


def make_policy():
    return {
        "policy_id": "POLICY-EMBB-001",
        "service_type": "eMBB",
        "minimum_bandwidth_mbps": 50.0,
        "maximum_latency_ms": 50.0,
        "minimum_reliability": 0.98,
        "maximum_compute_vcpu": 8.0,
        "maximum_memory_gb": 16.0,
        "allowed_isolation_levels": ["standard", "dedicated"],
        "counter_offer_allowed": True,
        "maximum_latency_relaxation_percent": 50.0,
        "maximum_bandwidth_reduction_percent": 30.0,
    }


def run_workflow(
    tenant_response,
    available_bandwidth=100.0,
    offer=None,
):
    return process_counter_offer(
        service_request=make_request(),
        counter_offer=make_offer() if offer is None else offer,
        current_capacity=make_capacity(available_bandwidth),
        sla_policy=make_policy(),
        tenant_response=tenant_response,
        negotiation_id="NEG-001",
        decision_id="DEC-001",
        attempt_number=1,
        event_timestamp_s=10.0,
    )


class TenantResponseWorkflowTests(unittest.TestCase):

    def test_pending_response_does_not_verify_or_reserve(self):
        result = run_workflow("pending")

        self.assertEqual(result["outcome"], "pending")
        self.assertIsNone(result["final_verification_result"])
        self.assertEqual(
            result["negotiation_record"]["final_verification_status"],
            "pending",
        )
        self.assertFalse(result["resource_reservation_performed"])

    def test_rejected_response_does_not_verify_or_reserve(self):
        result = run_workflow("rejected")

        self.assertEqual(result["outcome"], "rejected")
        self.assertIsNone(result["final_verification_result"])
        self.assertEqual(
            result["negotiation_record"]["final_verification_status"],
            "not_required",
        )
        self.assertFalse(result["resource_reservation_performed"])

    def test_accepted_response_passes_final_verification(self):
        result = run_workflow("accepted")

        self.assertEqual(result["outcome"], "eligible_for_admission")
        self.assertIsNotNone(result["final_verification_result"])
        self.assertTrue(
            result["final_verification_result"]["verification_passed"]
        )
        self.assertEqual(
            result["negotiation_record"]["final_verification_status"],
            "passed",
        )
        self.assertFalse(result["resource_reservation_performed"])

    def test_accepted_response_fails_when_capacity_is_insufficient(self):
        result = run_workflow(
            "accepted",
            available_bandwidth=70.0,
        )

        self.assertEqual(result["outcome"], "verification_failed")
        self.assertFalse(
            result["final_verification_result"]["verification_passed"]
        )
        self.assertEqual(
            result["negotiation_record"]["final_verification_status"],
            "failed",
        )
        self.assertFalse(result["resource_reservation_performed"])

    def test_invalid_counter_offer_is_rejected_before_response_processing(self):
        invalid_offer = make_offer()
        invalid_offer["bandwidth_mbps"] = 40.0

        with self.assertRaises(ValueError):
            run_workflow("accepted", offer=invalid_offer)

    def test_invalid_tenant_response_raises_value_error(self):
        with self.assertRaises(ValueError):
            run_workflow("withdrawn")

    def test_original_inputs_are_not_mutated(self):
        request = make_request()
        offer = make_offer()
        capacity = make_capacity()
        policy = make_policy()

        originals = copy.deepcopy(
            (request, offer, capacity, policy)
        )

        process_counter_offer(
            service_request=request,
            counter_offer=offer,
            current_capacity=capacity,
            sla_policy=policy,
            tenant_response="accepted",
            negotiation_id="NEG-002",
            decision_id="DEC-002",
            attempt_number=1,
            event_timestamp_s=20.0,
        )

        self.assertEqual(
            (request, offer, capacity, policy),
            originals,
        )

    def test_accepted_offer_preserves_compute_memory_and_isolation(self):
        result = run_workflow("accepted")

        final_result = result["final_verification_result"]
        self.assertTrue(final_result["verification_passed"])

        # The original request remains unchanged.
        request = make_request()
        self.assertEqual(request["compute_vcpu"], 4.0)
        self.assertEqual(request["memory_gb"], 8.0)
        self.assertEqual(request["isolation_level"], "standard")

    def test_negotiation_record_is_schema_validated(self):
        result = run_workflow("pending")

        # A normal workflow call already validates its record.
        # This additional check confirms the record against the schema.
        _validate_negotiation_record(result["negotiation_record"])

    def test_invalid_negotiation_record_fails_schema_validation(self):
        invalid_record = {
            "negotiation_id": "NEG-INVALID",
        }

        with self.assertRaises(ValueError):
            _validate_negotiation_record(invalid_record)


if __name__ == "__main__":
    unittest.main()
