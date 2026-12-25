import unittest

from tests.experiments.test_a3_batch_scheduler import make_item
from slice_verifier.experiments.e1_method_registry import (
    build_e1_method_registry,
)


class TestE1FiveArmSmoke(unittest.TestCase):

    def setUp(self):
        self.item = make_item(
            "E1-smoke-001",
            arrival=1,
            regime="normal",
            seed=42,
        )

        self.item["request"]["tenant_id"] = "synthetic-tenant-001"

        self.item["capacity_snapshot"].update({
            "capacity_snapshot_id": "synthetic-capacity-001",
            "timestamp_s": 1.0,
            "network_id": "synthetic-network-001",
            "total_bandwidth_mbps": 1000.0,
            "total_compute_vcpu": 128.0,
            "total_memory_gb": 512.0,
            "baseline_latency_ms": 5.0,
            "capacity_status": "normal",
        })

        self.item["sla_policy"].update({
            "policy_id": "synthetic-policy-001",
            "counter_offer_allowed": True,
            "maximum_bandwidth_reduction_percent": 20.0,
            "maximum_latency_relaxation_percent": 20.0,
        })

        self.registry = build_e1_method_registry()

    def test_all_five_adapters_execute(self):
        self.assertEqual(
            set(self.registry),
            {"A1", "A2", "A3", "A4", "A5"},
        )

        for arm_id in ("A1", "A2", "A3", "A4", "A5"):
            with self.subTest(arm=arm_id):
                records = self.registry[arm_id]().run_batch([self.item])

                self.assertEqual(len(records), 1)
                record = records[0]

                self.assertEqual(
                    record["request_id"], "E1-smoke-001"
                )
                self.assertEqual(record["seed"], 42)
                self.assertEqual(record["arm_id"], arm_id)
                self.assertIn(
                    record["decision"],
                    ("admit", "reject", "counter_offer", "not_evaluated"),
                )
                self.assertEqual(
                    record["performance_evidence_status"],
                    "unavailable",
                )

    def test_a1_a2_a4_produce_admission_decisions(self):
        for arm_id in ("A1", "A2", "A4"):
            with self.subTest(arm=arm_id):
                record = self.registry[arm_id]().run_batch(
                    [self.item]
                )[0]
                self.assertIn(
                    record["decision"],
                    ("admit", "reject", "counter_offer"),
                )

    def test_a3_solver_unavailability_is_explicit(self):
        record = self.registry["A3"]().run_batch(
            [self.item]
        )[0]

        if record.get("solver_status") == "solver_unavailable":
            self.assertEqual(record["decision"], "not_evaluated")
            self.assertIsNone(record["decision_latency_ms"])

    def test_a5_coordinator_returns_decision(self):
        record = self.registry["A5"]().run_batch(
            [self.item]
        )[0]

        self.assertIn(
            record["decision"],
            ("admit", "reject", "counter_offer"),
        )
        self.assertIsInstance(record["decision_latency_ms"], (int, float))


if __name__ == "__main__":
    unittest.main()
