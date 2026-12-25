"""Unit tests for deterministic resource reservation and release."""

import copy
import unittest

from slice_verifier.admission.resource_manager import ResourceManager


def make_capacity():
    return {
        "capacity_snapshot_id": "CAP-001",
        "timestamp_s": 0.0,
        "network_id": "NETWORK-001",
        "total_bandwidth_mbps": 1000.0,
        "available_bandwidth_mbps": 800.0,
        "total_compute_vcpu": 128.0,
        "available_compute_vcpu": 100.0,
        "total_memory_gb": 512.0,
        "available_memory_gb": 400.0,
        "baseline_latency_ms": 5.0,
        "capacity_status": "normal",
    }


def make_allocation():
    return {
        "bandwidth_mbps": 100.0,
        "compute_vcpu": 8.0,
        "memory_gb": 32.0,
    }


class ResourceManagerTests(unittest.TestCase):

    def setUp(self):
        self.capacity = make_capacity()
        self.manager = ResourceManager(self.capacity)

    def reserve_one(self):
        return self.manager.reserve(
            reservation_id="RES-001",
            request_id="REQ-001",
            allocation=make_allocation(),
            start_time_s=10.0,
            end_time_s=100.0,
        )

    def test_successful_reservation(self):
        result = self.reserve_one()

        snapshot = self.manager.snapshot()

        self.assertEqual(result["status"], "active")
        self.assertEqual(snapshot["available_bandwidth_mbps"], 700.0)
        self.assertEqual(snapshot["available_compute_vcpu"], 92.0)
        self.assertEqual(snapshot["available_memory_gb"], 368.0)

    def test_successful_release_restores_capacity(self):
        self.reserve_one()

        result = self.manager.release("RES-001", 100.0)

        self.assertEqual(result["status"], "released")
        self.assertEqual(
            self.manager.snapshot(),
            self.capacity,
        )
        self.assertEqual(self.manager.active_reservations(), {})

    def test_insufficient_bandwidth_rejected(self):
        allocation = make_allocation()
        allocation["bandwidth_mbps"] = 900.0

        with self.assertRaises(ValueError):
            self.manager.reserve(
                "RES-002", "REQ-002", allocation, 10.0, 100.0
            )

    def test_insufficient_compute_rejected(self):
        allocation = make_allocation()
        allocation["compute_vcpu"] = 101.0

        with self.assertRaises(ValueError):
            self.manager.reserve(
                "RES-002", "REQ-002", allocation, 10.0, 100.0
            )

    def test_insufficient_memory_rejected(self):
        allocation = make_allocation()
        allocation["memory_gb"] = 401.0

        with self.assertRaises(ValueError):
            self.manager.reserve(
                "RES-002", "REQ-002", allocation, 10.0, 100.0
            )

    def test_failed_reservation_does_not_partially_deduct_resources(self):
        allocation = make_allocation()
        allocation["bandwidth_mbps"] = 900.0

        before = self.manager.snapshot()

        with self.assertRaises(ValueError):
            self.manager.reserve(
                "RES-002", "REQ-002", allocation, 10.0, 100.0
            )

        self.assertEqual(self.manager.snapshot(), before)
        self.assertEqual(self.manager.active_reservations(), {})
        self.assertEqual(self.manager.event_log(), [])

    def test_duplicate_active_reservation_rejected(self):
        self.reserve_one()

        with self.assertRaises(ValueError):
            self.reserve_one()

    def test_release_before_expiry_rejected(self):
        self.reserve_one()

        with self.assertRaises(ValueError):
            self.manager.release("RES-001", 99.0)

        self.assertIn("RES-001", self.manager.active_reservations())

    def test_duplicate_release_rejected(self):
        self.reserve_one()
        self.manager.release("RES-001", 100.0)

        with self.assertRaises(ValueError):
            self.manager.release("RES-001", 101.0)

    def test_release_expired_reservations_in_deterministic_order(self):
        self.manager.reserve(
            "RES-B", "REQ-B",
            make_allocation(), 10.0, 80.0
        )

        self.manager.reserve(
            "RES-A", "REQ-A",
            make_allocation(), 10.0, 80.0
        )

        self.manager.reserve(
            "RES-C", "REQ-C",
            make_allocation(), 10.0, 120.0
        )

        released = self.manager.release_expired(100.0)

        self.assertEqual(
            [item["reservation_id"] for item in released],
            ["RES-A", "RES-B"],
        )
        self.assertIn("RES-C", self.manager.active_reservations())

    def test_invalid_initial_capacity_rejected(self):
        capacity = make_capacity()
        capacity["available_bandwidth_mbps"] = 1200.0

        with self.assertRaises(ValueError):
            ResourceManager(capacity)

    def test_original_capacity_is_not_mutated(self):
        original = copy.deepcopy(self.capacity)

        self.reserve_one()
        self.manager.release("RES-001", 100.0)

        self.assertEqual(self.capacity, original)

    def test_event_log_contains_reservation_and_release(self):
        self.reserve_one()
        self.manager.release("RES-001", 100.0)

        events = self.manager.event_log()

        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event_type"], "reservation")
        self.assertEqual(events[1]["event_type"], "release")

    def test_invalid_allocation_rejected(self):
        allocation = make_allocation()
        allocation["compute_vcpu"] = float("nan")

        with self.assertRaises(ValueError):
            self.manager.reserve(
                "RES-002", "REQ-002", allocation, 10.0, 100.0
            )


if __name__ == "__main__":
    unittest.main()
