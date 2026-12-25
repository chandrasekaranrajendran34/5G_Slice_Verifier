import unittest

from slice_verifier.agents.provider_negotiation_adapter import (
    ProviderNegotiationAdapter,
)


class MockProviderAgent:
    def __init__(self):
        self.called = False

    def propose(self, service_request, sla_policy, resource_assessment):
        self.called = True
        return {
            "decision": "counter_offer",
            "reason": "Validated mock proposal",
            "counter_offer": {
                "bandwidth_mbps": 80,
                "compute_vcpu": 8,
                "memory_gb": 16,
                "latency_requirement_ms": 21,
                "reliability_requirement": 0.99,
                "isolation_level": "standard",
            },
            "counter_offer_validation_passed": True,
            "counter_offer_validation": {"valid": True, "errors": []},
            "provider": "mock",
            "model": "test-model",
            "usage": {"total_tokens": 20},
            "evidence": {},
        }


class TestProviderNegotiationAdapter(unittest.TestCase):
    def setUp(self):
        self.provider = MockProviderAgent()
        self.adapter = ProviderNegotiationAdapter(self.provider)

        self.payload = {
            "service_request": {"request_id": "REQ-001"},
            "counter_offer": {},
            "current_capacity": {"available_bandwidth_mbps": 500},
            "sla_policy": {"counter_offer_allowed": True},
            "tenant_response": "pending",
            "negotiation_id": "NEG-001",
            "decision_id": "DEC-001",
            "attempt_number": 1,
            "event_timestamp_s": 100.0,
        }

    def test_valid_payload_calls_provider(self):
        result = self.adapter.process(self.payload, None)

        self.assertTrue(self.provider.called)
        self.assertEqual(result["decision"], "counter_offer")
        self.assertTrue(result["validation_passed"])
        self.assertFalse(result["resource_reservation_performed"])

    def test_missing_payload_fails_closed(self):
        payload = dict(self.payload)
        del payload["sla_policy"]

        result = self.adapter.process(payload, None)

        self.assertEqual(result["decision"], "reject")
        self.assertFalse(result["validation_passed"])
        self.assertFalse(self.provider.called)

    def test_non_pending_tenant_response_does_not_call_provider(self):
        payload = dict(self.payload)
        payload["tenant_response"] = "rejected"

        result = self.adapter.process(payload, None)

        self.assertEqual(result["decision"], "reject")
        self.assertFalse(self.provider.called)


    def test_coordinator_counter_offer_is_preserved(self):
        original_offer = {
            "bandwidth_mbps": 60,
            "compute_vcpu": 4,
            "memory_gb": 8,
            "latency_requirement_ms": 25,
            "reliability_requirement": 0.98,
            "isolation_level": "standard",
        }

        payload = dict(self.payload)
        payload["counter_offer"] = original_offer

        result = self.adapter.process(payload, None)

        self.assertEqual(
            result["evidence"]["resource_assessment"]["counter_offer"],
            original_offer,
        )


if __name__ == "__main__":
    unittest.main()
