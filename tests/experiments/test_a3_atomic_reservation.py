import unittest
from unittest.mock import patch

from tests.experiments.test_a3_batch_scheduler import make_item
from slice_verifier.experiments.a3_batch_scheduler import (
    A3BatchScheduler,
    ResourceManager,
)


class ControlledScheduler(A3BatchScheduler):
    def __init__(self, selected_ids):
        super().__init__(window_seconds=60.0)
        self.selected_ids = selected_ids

    def _solve(self, model):
        return {
            "status": "optimal",
            "optimal": True,
            "selected_request_ids": self.selected_ids,
            "objective_value": 1.0,
            "solver": "controlled-test",
            "message": "Controlled integration test",
        }


class TestA3AtomicReservation(unittest.TestCase):

    def test_over_capacity_selection_reserves_nothing(self):
        first = make_item("atomic-A", 1)
        second = make_item("atomic-B", 2)

        for item in (first, second):
            item["request"]["bandwidth_mbps"] = 60.0
            item["request"]["compute_vcpu"] = 2.0
            item["request"]["memory_gb"] = 4.0
            item["request"]["duration_s"] = 120.0
            item["capacity_snapshot"] = {
                "available_bandwidth_mbps": 100.0,
                "available_compute_vcpu": 10.0,
                "available_memory_gb": 20.0,
            }

        scheduler = ControlledScheduler(["atomic-A", "atomic-B"])

        with patch.object(ResourceManager, "reserve", autospec=True) as reserve:
            records = scheduler.run([first, second])

        self.assertEqual(len(records), 2)
        self.assertTrue(
            all(r.get("solver_status") == "invalid_solution" for r in records)
        )
        self.assertTrue(
            all(r["solution_validation_status"] == "failed" for r in records)
        )
        self.assertTrue(
            all(r["solution_validation_passed"] is False for r in records)
        )
        self.assertTrue(
            all(r["solution_validation_errors"] for r in records)
        )
        self.assertTrue(
            all(r["decision"] == "not_evaluated" for r in records)
        )
        self.assertEqual(reserve.call_count, 0)

    def test_unknown_solver_selection_reserves_nothing(self):
        item = make_item("known-request", 1)
        scheduler = ControlledScheduler(["unknown-request"])

        with patch.object(ResourceManager, "reserve", autospec=True) as reserve:
            with self.assertRaisesRegex(ValueError, "unknown request IDs"):
                scheduler.run([item])

        self.assertEqual(reserve.call_count, 0)


if __name__ == "__main__":
    unittest.main()
