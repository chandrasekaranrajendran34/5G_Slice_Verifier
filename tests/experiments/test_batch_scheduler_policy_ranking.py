import unittest
from collections import defaultdict

from slice_verifier.experiments.batch_scheduler import BatchScheduler
from slice_verifier.experiments.workload_context import WorkloadContext


class TestBatchSchedulerPolicyRanking(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        context = WorkloadContext.load("data/generated", 42)
        cls.items = list(context.iter_requests())
        cls.scheduler = BatchScheduler(60.0)

    def test_a2_ranking_is_deterministic(self):
        items = self.items[:10]
        capacity = items[0]["capacity_snapshot"]

        first = self.scheduler._rank(items, "A2", capacity)
        second = self.scheduler._rank(items, "A2", capacity)

        self.assertEqual(
            [x["request"]["request_id"] for x in first],
            [x["request"]["request_id"] for x in second],
        )

    def test_a4_ranking_is_deterministic(self):
        items = self.items[:10]
        capacity = items[0]["capacity_snapshot"]

        first = self.scheduler._rank(items, "A4", capacity)
        second = self.scheduler._rank(items, "A4", capacity)

        self.assertEqual(
            [x["request"]["request_id"] for x in first],
            [x["request"]["request_id"] for x in second],
        )

    def test_a2_and_a4_are_distinct_on_seed_42(self):
        windows = defaultdict(list)

        for item in self.items:
            key = (
                item["capacity_regime"],
                int(item["request"]["arrival_time_s"] // 60),
            )
            windows[key].append(item)

        different = 0

        for items in windows.values():
            capacity = items[0]["capacity_snapshot"]

            a2 = self.scheduler._rank(items, "A2", capacity)
            a4 = self.scheduler._rank(items, "A4", capacity)

            a2_ids = [x["request"]["request_id"] for x in a2]
            a4_ids = [x["request"]["request_id"] for x in a4]

            self.assertEqual(set(a2_ids), set(a4_ids))

            if a2_ids != a4_ids:
                different += 1

        self.assertGreater(different, 0)

    def test_a4_ranking_preserves_all_requests(self):
        for regime in ("normal", "near_capacity", "overloaded"):
            items = [
                x for x in self.items
                if x["capacity_regime"] == regime
            ]
            capacity = items[0]["capacity_snapshot"]

            ranked = self.scheduler._rank(items, "A4", capacity)

            self.assertEqual(len(ranked), len(items))
            self.assertEqual(
                {x["request"]["request_id"] for x in ranked},
                {x["request"]["request_id"] for x in items},
            )


if __name__ == "__main__":
    unittest.main()
