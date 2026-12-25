import unittest

from slice_verifier.experiments.baseline_engine import BaselineEngine
from slice_verifier.experiments.workload_context import WorkloadContext


class TestBaselineEngine(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.context = WorkloadContext.load("data/generated", 42)
        cls.items = list(cls.context.iter_requests())

    def test_feasible_request_is_admitted(self):
        item = self.items[0]
        engine = BaselineEngine(item["capacity_snapshot"])

        result = engine.decide(
            item["request"],
            item["sla_policy"],
            "TEST",
        )

        self.assertEqual(result["decision"], "admit")
        self.assertIsNotNone(result["reservation"])

    def test_reservation_reduces_capacity(self):
        item = self.items[0]
        engine = BaselineEngine(item["capacity_snapshot"])

        result = engine.decide(
            item["request"],
            item["sla_policy"],
            "TEST",
        )

        before = result["capacity_before"]
        after = result["capacity_after"]

        self.assertLess(
            after["available_bandwidth_mbps"],
            before["available_bandwidth_mbps"],
        )

    def test_performance_evidence_remains_unavailable(self):
        item = self.items[0]
        engine = BaselineEngine(item["capacity_snapshot"])

        result = engine.decide(
            item["request"],
            item["sla_policy"],
            "TEST",
        )

        self.assertEqual(
            result["performance_evidence_status"],
            "unavailable",
        )

    def test_allocation_fields(self):
        allocation = BaselineEngine.allocation_for(
            self.items[0]["request"]
        )

        self.assertEqual(
            set(allocation),
            {"bandwidth_mbps", "compute_vcpu", "memory_gb"},
        )


if __name__ == "__main__":
    unittest.main()
