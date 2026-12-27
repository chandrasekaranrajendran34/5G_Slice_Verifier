import unittest
from types import SimpleNamespace

from slice_verifier.experiments.a3_solver import solve_a3_milp
from slice_verifier.experiments.a3_milp_model import build_a3_model


CAPACITY = {
    "bandwidth_mbps": 100.0,
    "compute_vcpu": 10.0,
    "memory_gb": 20.0,
}


def make_model():
    candidates = [{
        "request_id": "r1",
        "priority": 5,
        "allocation": {
            "bandwidth_mbps": 20,
            "compute_vcpu": 2,
            "memory_gb": 3,
        },
        "start_time_s": 0,
        "end_time_s": 10,
        "eligible": True,
    }]
    return build_a3_model(candidates, CAPACITY)


class TestA3Solver(unittest.TestCase):

    def test_missing_scipy_reports_unavailable(self):
        from unittest.mock import patch
        with patch.dict("sys.modules", {"scipy": None, "scipy.optimize": None}):
            result = solve_a3_milp(make_model())
        self.assertEqual(result["status"], "solver_unavailable")
        self.assertFalse(result["optimal"])

    def test_injected_solver_receives_model(self):
        captured = {}

        def fake_solver(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                status=0,
                x=[1.0],
                fun=-5.0,
                message="test solver success",
            )

        result = solve_a3_milp(make_model(), milp_function=fake_solver)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["selected_request_ids"], ["r1"])
        self.assertEqual(result["objective_value"], 5.0)
        self.assertIn("integrality", captured)
        self.assertIn("bounds", captured)

    def test_injected_solver_no_solution(self):
        def fake_solver(**kwargs):
            return SimpleNamespace(
                status=2, x=None, fun=None, message="infeasible"
            )

        result = solve_a3_milp(make_model(), milp_function=fake_solver)
        self.assertEqual(result["status"], "no_solution")
        self.assertFalse(result["optimal"])

    def test_injected_solver_exception(self):
        def fake_solver(**kwargs):
            raise RuntimeError("controlled failure")

        result = solve_a3_milp(make_model(), milp_function=fake_solver)
        self.assertEqual(result["status"], "solver_error")
        self.assertFalse(result["optimal"])


if __name__ == "__main__":
    unittest.main()
