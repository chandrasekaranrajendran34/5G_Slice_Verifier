import unittest

from slice_verifier.experiments.workload_context import (
    WorkloadContext,
    WorkloadContextError,
)


class TestWorkloadContext(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.context = WorkloadContext.load(
            "data/generated", 42, expected_requests=300
        )

    def test_loads_all_requests(self):
        self.assertEqual(len(self.context.requests), 300)

    def test_loads_capacity_snapshots(self):
        self.assertEqual(len(self.context.capacities), 3)

    def test_resolves_request(self):
        request_id = next(iter(self.context.requests))
        result = self.context.resolve(request_id)

        self.assertEqual(result["request"]["request_id"], request_id)
        self.assertIn("capacity_snapshot", result)
        self.assertIn("sla_policy", result)
        self.assertIn("capacity_regime", result)

    def test_every_request_resolves(self):
        results = list(self.context.iter_requests())
        self.assertEqual(len(results), 300)

    def test_unknown_request_rejected(self):
        with self.assertRaises(WorkloadContextError):
            self.context.resolve("UNKNOWN_REQUEST")

    def test_missing_capacity_reference_rejected(self):
        dataset = {
            "seed": 42,
            "service_requests": [
                {"request_id": "R1", "service_type": "eMBB"}
            ],
            "capacity_snapshots": [],
            "sla_policies": {"eMBB": {}},
            "request_capacity_map": [
                {
                    "request_id": "R1",
                    "capacity_snapshot_id": "UNKNOWN",
                    "capacity_regime": "normal",
                    "scenario_id": "S1",
                }
            ],
        }

        with self.assertRaises(WorkloadContextError):
            WorkloadContext(dataset)


if __name__ == "__main__":
    unittest.main()
