import unittest

from slice_verifier.experiments.a3_milp_model import (
    A3ModelError,
    build_a3_model,
    solve_a3_exact,
)


CAPACITY = {
    "bandwidth_mbps": 100.0,
    "compute_vcpu": 10.0,
    "memory_gb": 20.0,
}


def candidate(rid, priority, bandwidth, start=0, end=10,
              compute=1, memory=1, eligible=True):
    return {
        "request_id": rid,
        "priority": priority,
        "allocation": {
            "bandwidth_mbps": bandwidth,
            "compute_vcpu": compute,
            "memory_gb": memory,
        },
        "start_time_s": start,
        "end_time_s": end,
        "eligible": eligible,
    }


class TestA3MilpModel(unittest.TestCase):

    def test_priority_weighted_selection(self):
        model = build_a3_model([
            candidate("low", 1, 60),
            candidate("high", 5, 60),
        ], CAPACITY)
        result = solve_a3_exact(model)
        self.assertEqual(result["selected_request_ids"], ["high"])

    def test_overlapping_durations_are_constrained(self):
        model = build_a3_model([
            candidate("first", 4, 60, 0, 20),
            candidate("second", 5, 60, 10, 30),
        ], CAPACITY)
        result = solve_a3_exact(model)
        self.assertEqual(result["selected_request_ids"], ["second"])

    def test_non_overlapping_services_can_both_be_admitted(self):
        model = build_a3_model([
            candidate("first", 3, 80, 0, 10),
            candidate("second", 3, 80, 10, 20),
        ], CAPACITY)
        result = solve_a3_exact(model)
        self.assertEqual(set(result["selected_request_ids"]),
                         {"first", "second"})

    def test_existing_reservation_reduces_capacity(self):
        reservation = {
            "allocation": {
                "bandwidth_mbps": 60,
                "compute_vcpu": 1,
                "memory_gb": 1,
            },
            "start_time_s": 0,
            "end_time_s": 20,
        }
        model = build_a3_model([
            candidate("candidate", 5, 50),
        ], CAPACITY, [reservation])
        self.assertEqual(solve_a3_exact(model)["selected_request_ids"], [])

    def test_ineligible_candidate_is_not_selected(self):
        model = build_a3_model([
            candidate("ineligible", 100, 1, eligible=False),
            candidate("eligible", 1, 1),
        ], CAPACITY)
        self.assertEqual(
            solve_a3_exact(model)["selected_request_ids"], ["eligible"]
        )

    def test_deterministic_tie_breaking(self):
        model = build_a3_model([
            candidate("a", 2, 60),
            candidate("b", 2, 60),
        ], CAPACITY)
        first = solve_a3_exact(model)
        second = solve_a3_exact(model)
        self.assertEqual(first, second)
        self.assertEqual(first["selected_request_ids"], ["a"])

    def test_duplicate_request_ids_rejected(self):
        with self.assertRaises(A3ModelError):
            build_a3_model([
                candidate("same", 1, 1),
                candidate("same", 2, 1),
            ], CAPACITY)

    def test_invalid_service_interval_rejected(self):
        with self.assertRaises(A3ModelError):
            build_a3_model([
                candidate("bad", 1, 1, start=5, end=5)
            ], CAPACITY)

    def test_exact_solver_size_limit(self):
        model = build_a3_model([
            candidate("r{}".format(i), 1, 1) for i in range(3)
        ], CAPACITY)
        with self.assertRaises(A3ModelError):
            solve_a3_exact(model, max_candidates=2)


if __name__ == "__main__":
    unittest.main()
