import unittest

from slice_verifier.experiments.a3_solution_validator import (
    validate_a3_solution,
)


CAPACITY = {
    "bandwidth_mbps": 100,
    "compute_vcpu": 16,
    "memory_gb": 64,
}


def candidate(request_id, start, end, bw=10, cpu=2, mem=4, eligible=True):
    return {
        "request_id": request_id,
        "priority": 3,
        "allocation": {
            "bandwidth_mbps": bw,
            "compute_vcpu": cpu,
            "memory_gb": mem,
        },
        "start_time_s": start,
        "end_time_s": end,
        "eligible": eligible,
    }


class A3SolutionValidatorTests(unittest.TestCase):

    def test_valid_selection(self):
        result = validate_a3_solution(
            [candidate("A", 0, 60)],
            CAPACITY,
            ["A"],
        )
        self.assertTrue(result["valid"])

    def test_unknown_id_rejected(self):
        result = validate_a3_solution(
            [candidate("A", 0, 60)],
            CAPACITY,
            ["UNKNOWN"],
        )
        self.assertFalse(result["valid"])

    def test_ineligible_id_rejected(self):
        result = validate_a3_solution(
            [candidate("A", 0, 60, eligible=False)],
            CAPACITY,
            ["A"],
        )
        self.assertFalse(result["valid"])

    def test_overlapping_bandwidth_excess_rejected(self):
        items = [
            candidate("A", 0, 100, bw=60),
            candidate("B", 50, 150, bw=60),
        ]
        result = validate_a3_solution(items, CAPACITY, ["A", "B"])
        self.assertFalse(result["valid"])

    def test_non_overlapping_intervals_accepted(self):
        items = [
            candidate("A", 0, 60, bw=80),
            candidate("B", 60, 120, bw=80),
        ]
        result = validate_a3_solution(items, CAPACITY, ["A", "B"])
        self.assertTrue(result["valid"])

    def test_existing_reservation_included(self):
        items = [candidate("A", 50, 100, bw=60)]
        existing = [{
            "allocation": {
                "bandwidth_mbps": 50,
                "compute_vcpu": 1,
                "memory_gb": 1,
            },
            "start_time_s": 0,
            "end_time_s": 80,
        }]
        result = validate_a3_solution(
            items, CAPACITY, ["A"], existing
        )
        self.assertFalse(result["valid"])

    def test_compute_excess_rejected(self):
        items = [candidate("A", 0, 100, cpu=17)]
        result = validate_a3_solution(items, CAPACITY, ["A"])
        self.assertFalse(result["valid"])

    def test_memory_excess_rejected(self):
        items = [candidate("A", 0, 100, mem=65)]
        result = validate_a3_solution(items, CAPACITY, ["A"])
        self.assertFalse(result["valid"])

    def test_duplicate_selection_rejected(self):
        result = validate_a3_solution(
            [candidate("A", 0, 60)],
            CAPACITY,
            ["A", "A"],
        )
        self.assertFalse(result["valid"])


if __name__ == "__main__":
    unittest.main()
