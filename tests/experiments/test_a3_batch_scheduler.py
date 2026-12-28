import unittest

from slice_verifier.experiments.a3_batch_scheduler import A3BatchScheduler


def make_item(request_id, arrival, regime="normal", seed=42):
    return {
        "seed": seed,
        "capacity_regime": regime,
        "request": {
            "request_id": request_id,
            "arrival_time_s": arrival,
            "duration_s": 120.0,
            "bandwidth_mbps": 20.0,
            "compute_vcpu": 2.0,
            "memory_gb": 4.0,
            "priority": 3,
            "service_type": "eMBB",
            "latency_requirement_ms": 20.0,
            "reliability_requirement": 0.999,
            "isolation_level": "standard",
        },
        "capacity_snapshot": {
            "available_bandwidth_mbps": 100.0,
            "available_compute_vcpu": 10.0,
            "available_memory_gb": 20.0,
        },
        "sla_policy": {
            "service_type": "eMBB",
            "minimum_bandwidth_mbps": 10.0,
            "maximum_compute_vcpu": 10.0,
            "maximum_memory_gb": 20.0,
            "maximum_latency_ms": 50.0,
            "minimum_reliability": 0.99,
            "allowed_isolation_levels": ["standard"],
        },
    }


def successful_solver(**kwargs):
    n = len(kwargs["c"])
    return type("Result", (), {
        "status": 0,
        "x": [1.0] * n,
        "fun": -float(n),
        "message": "controlled test success",
    })()


class TestA3BatchScheduler(unittest.TestCase):

    def test_unavailable_solver_is_explicit(self):
        scheduler = A3BatchScheduler()
        from unittest.mock import patch
        with patch.dict("sys.modules", {"scipy": None, "scipy.optimize": None}):
            records = scheduler.run([make_item("r1", 1)])
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["solver_status"], "solver_unavailable")
        self.assertEqual(record["decision"], "not_evaluated")
        self.assertEqual(record["solution_validation_status"], "not_run")
        self.assertIsNone(record["solution_validation_passed"])
        self.assertIsNone(record["resource_feasibility"])
        self.assertIsNone(record["verification_passed"])

    def test_successful_solver_returns_decision(self):
        scheduler = A3BatchScheduler(solver_function=successful_solver)
        records = scheduler.run([make_item("r1", 1)])
        record = records[0]
        self.assertEqual(record["solver_status"], "optimal")
        self.assertEqual(record["decision"], "admit")
        self.assertTrue(record["sla_policy_compatibility"])
        self.assertEqual(record["sla_policy_compatibility"], record["sla_compatible"])
        self.assertTrue(record["sla_policy_checks"])
        self.assertEqual(record["sla_violated_constraints"], [])
        self.assertIsNone(record["resource_feasibility"])
        self.assertIsNone(record["verification_passed"])
        self.assertEqual(record["verification_evidence_status"], "partial")
        self.assertEqual(record["solution_validation_status"], "passed")
        self.assertTrue(record["solution_validation_passed"])
        self.assertEqual(record["solution_validation_errors"], [])

    def test_requests_are_grouped_by_window(self):
        scheduler = A3BatchScheduler(solver_function=successful_solver)
        records = scheduler.run([
            make_item("r1", 1),
            make_item("r2", 20),
            make_item("r3", 61),
        ])
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0]["window_id"], 0)
        self.assertEqual(records[1]["window_id"], 0)
        self.assertEqual(records[2]["window_id"], 1)

    def test_scenarios_remain_separate(self):
        scheduler = A3BatchScheduler(solver_function=successful_solver)
        records = scheduler.run([
            make_item("r1", 1, "normal"),
            make_item("r2", 1, "overloaded"),
        ])
        self.assertEqual(len(records), 2)
        self.assertEqual(
            {x["capacity_regime"] for x in records},
            {"normal", "overloaded"},
        )

    def test_duplicate_requests_rejected(self):
        scheduler = A3BatchScheduler()
        with self.assertRaises(ValueError):
            scheduler.run([
                make_item("same", 1),
                make_item("same", 2),
            ])

    def test_invalid_window_rejected(self):
        with self.assertRaises(ValueError):
            A3BatchScheduler(window_seconds=0)

    def test_performance_evidence_unavailable(self):
        scheduler = A3BatchScheduler()
        records = scheduler.run([make_item("r1", 1)])
        self.assertEqual(
            records[0]["performance_evidence_status"], "unavailable"
        )


if __name__ == "__main__":
    unittest.main()
