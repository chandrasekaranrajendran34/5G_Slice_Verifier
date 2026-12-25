import unittest

from slice_verifier.experiments.e1_method_registry import (
    BatchArmAdapter,
    A3ArmAdapter,
    A5ArmAdapter,
    build_e1_method_registry,
    _normalise_records,
)


def make_item(request_id, seed=42):
    return {
        "request": {"request_id": request_id},
        "capacity_snapshot": {},
        "sla_policy": {},
        "capacity_regime": "normal",
        "seed": seed,
    }


class FakeBatchScheduler:
    def __init__(self):
        self.received_policy = None

    def run(self, items, policy):
        self.received_policy = policy
        return [
            {
                "request_id": item["request"]["request_id"],
                "decision": "admit",
            }
            for item in items
        ]


class FakeA3Scheduler:
    def run(self, items):
        return [
            {
                "request_id": item["request"]["request_id"],
                "decision": "reject",
                "solver_status": "optimal",
            }
            for item in items
        ]


class FakeA5Method:
    def __call__(self, request, capacity_snapshot, sla_policy,
                 capacity_regime, seed):
        return {
            "request_id": request["request_id"],
            "decision": "admit",
            "decision_latency_ms": 1.5,
        }


class TestE1MethodRegistry(unittest.TestCase):

    def test_registry_contains_all_five_arms(self):
        registry = build_e1_method_registry()
        self.assertEqual(set(registry), {"A1", "A2", "A3", "A4", "A5"})

    def test_all_factories_expose_batch_interface(self):
        registry = build_e1_method_registry()
        for factory in registry.values():
            self.assertTrue(callable(factory().run_batch))

    def test_batch_adapter_passes_correct_policy(self):
        scheduler = FakeBatchScheduler()
        adapter = BatchArmAdapter("A2", scheduler)
        records = adapter.run_batch([make_item("r1")])

        self.assertEqual(scheduler.received_policy, "A2")
        self.assertEqual(records[0]["decision"], "admit")
        self.assertEqual(records[0]["arm_id"], "A2")

    def test_a3_adapter_normalises_records(self):
        adapter = A3ArmAdapter(FakeA3Scheduler())
        records = adapter.run_batch([make_item("r1")])

        self.assertEqual(records[0]["decision"], "reject")
        self.assertEqual(records[0]["arm_id"], "A3")
        self.assertIsNone(records[0]["decision_latency_ms"])

    def test_a5_adapter_uses_per_request_method(self):
        adapter = A5ArmAdapter(FakeA5Method())
        records = adapter.run_batch([make_item("r1")])

        self.assertEqual(records[0]["decision"], "admit")
        self.assertEqual(records[0]["arm_id"], "A5")
        self.assertEqual(records[0]["decision_latency_ms"], 1.5)

    def test_missing_request_record_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "omitted"):
            _normalise_records([], [make_item("r1")], "A1")

    def test_duplicate_request_record_is_rejected(self):
        record = {"request_id": "r1", "decision": "admit"}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            _normalise_records([record, record], [make_item("r1")], "A1")

    def test_unknown_request_record_is_rejected(self):
        record = {"request_id": "unknown", "decision": "admit"}
        with self.assertRaisesRegex(ValueError, "unknown"):
            _normalise_records([record], [make_item("r1")], "A1")

    def test_duplicate_workload_ids_are_rejected(self):
        records = [{"request_id": "r1", "decision": "admit"}]
        with self.assertRaisesRegex(ValueError, "Duplicate workload"):
            _normalise_records(
                records, [make_item("r1"), make_item("r1")], "A1"
            )


if __name__ == "__main__":
    unittest.main()
