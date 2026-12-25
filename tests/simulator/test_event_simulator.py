"""Correctness tests for the event-driven 5G slice simulator."""

import copy
import unittest

from slice_verifier.simulator.event_simulator import (
    AdmissionPolicy,
    RequestRequirementsPolicy,
    run_scenario,
    run_simulation,
)


def make_capacity(regime="normal"):
    return {
        "capacity_snapshot_id": "CAP-" + regime.upper(),
        "timestamp_s": 0.0,
        "network_id": "NETWORK-001",
        "total_bandwidth_mbps": 1000.0,
        "available_bandwidth_mbps": 100.0,
        "total_compute_vcpu": 128.0,
        "available_compute_vcpu": 100.0,
        "total_memory_gb": 512.0,
        "available_memory_gb": 100.0,
        "baseline_latency_ms": 10.0,
        "capacity_status": regime,
    }


def make_request(request_id, arrival=0.0, duration=10.0):
    return {
        "request_id": request_id,
        "tenant_id": "TENANT-" + request_id,
        "arrival_time_s": arrival,
        "service_type": "eMBB",
        "bandwidth_mbps": 60.0,
        "compute_vcpu": 4.0,
        "memory_gb": 8.0,
        "latency_requirement_ms": 50.0,
        "reliability_requirement": 0.995,
        "priority": 3,
        "duration_s": duration,
        "isolation_level": "standard",
    }


def make_policy():
    return {
        "policy_id": "SLA-EMBB-001",
        "service_type": "eMBB",
        "minimum_bandwidth_mbps": 40.0,
        "maximum_latency_ms": 100.0,
        "minimum_reliability": 0.99,
        "maximum_compute_vcpu": 8.0,
        "maximum_memory_gb": 16.0,
        "allowed_isolation_levels": ["standard", "dedicated"],
        "counter_offer_allowed": True,
        "maximum_latency_relaxation_percent": 10.0,
        "maximum_bandwidth_reduction_percent": 20.0,
    }


def make_dataset(requests=None, capacity=None):
    if requests is None:
        requests = [make_request("REQ-001")]

    if capacity is None:
        capacity = make_capacity()

    regime = capacity["capacity_status"]

    return {
        "data_origin": "synthetic",
        "service_requests": copy.deepcopy(requests),
        "capacity_snapshots": [copy.deepcopy(capacity)],
        "request_capacity_map": [
            {
                "request_id": request["request_id"],
                "scenario_id": "SCENARIO-" + regime,
                "capacity_regime": regime,
                "capacity_snapshot_id": capacity[
                    "capacity_snapshot_id"
                ],
            }
            for request in requests
        ],
        "sla_policies": {
            "eMBB": make_policy(),
        },
    }


class ReducedBandwidthPolicy(AdmissionPolicy):
    """Custom policy proposing a smaller but SLA-valid allocation."""

    name = "reduced_bandwidth"

    def propose_allocation(
        self,
        service_request,
        current_capacity,
        sla_policy,
    ):
        return {
            "bandwidth_mbps": 40.0,
            "compute_vcpu": service_request["compute_vcpu"],
            "memory_gb": service_request["memory_gb"],
        }


class EventSimulatorTests(unittest.TestCase):

    def test_successful_admission_and_reservation(self):
        dataset = make_dataset()

        result = run_scenario(
            dataset,
            "normal",
            RequestRequirementsPolicy(),
            seed=42,
        )

        self.assertEqual(result["summary"]["request_count"], 1)
        self.assertEqual(result["summary"]["admitted_count"], 1)
        self.assertEqual(
            result["decisions"][0]["admission_outcome"],
            "admitted",
        )
        self.assertEqual(
            result["summary"]["reservation_event_count"],
            1,
        )
        self.assertEqual(
            result["summary"]["release_event_count"],
            1,
        )
        self.assertEqual(
            result["summary"]["remaining_active_reservations"],
            0,
        )

    def test_insufficient_resources_rejected(self):
        capacity = make_capacity()
        capacity["available_bandwidth_mbps"] = 50.0

        dataset = make_dataset(capacity=capacity)

        result = run_scenario(
            dataset,
            "normal",
            RequestRequirementsPolicy(),
        )

        decision = result["decisions"][0]

        self.assertEqual(
            decision["admission_outcome"],
            "rejected",
        )
        self.assertFalse(decision["verification_passed"])
        self.assertEqual(
            result["summary"]["reservation_event_count"],
            0,
        )
        self.assertEqual(result["resource_events"], [])

    def test_resources_released_before_later_arrival(self):
        requests = [
            make_request("REQ-001", arrival=0.0, duration=10.0),
            make_request("REQ-002", arrival=10.0, duration=10.0),
        ]

        dataset = make_dataset(requests=requests)

        result = run_scenario(
            dataset,
            "normal",
            RequestRequirementsPolicy(),
        )

        outcomes = {
            decision["request_id"]: decision["admission_outcome"]
            for decision in result["decisions"]
        }

        self.assertEqual(outcomes["REQ-001"], "admitted")
        self.assertEqual(outcomes["REQ-002"], "admitted")

        event_types = [
            event["event_type"]
            for event in result["resource_events"]
        ]

        # The first reservation must be released before the
        # second request receives its reservation.
        self.assertEqual(
            event_types,
            ["reservation", "release", "reservation", "release"],
        )

        self.assertEqual(
            result["resource_events"][1]["request_id"],
            "REQ-001",
        )
        self.assertEqual(
            result["resource_events"][2]["request_id"],
            "REQ-002",
        )

    def test_release_uses_actual_service_expiry_timestamp(self):
        requests = [
            make_request("REQ-001", arrival=0.0, duration=4.0),
            make_request("REQ-002", arrival=10.0, duration=10.0),
        ]

        dataset = make_dataset(requests=requests)

        result = run_scenario(
            dataset,
            "normal",
            RequestRequirementsPolicy(),
        )

        first_release = next(
            event
            for event in result["resource_events"]
            if (
                event["event_type"] == "release"
                and event["request_id"] == "REQ-001"
            )
        )

        self.assertEqual(first_release["event_time_s"], 4.0)

        second_reservation = next(
            event
            for event in result["resource_events"]
            if (
                event["event_type"] == "reservation"
                and event["request_id"] == "REQ-002"
            )
        )

        self.assertEqual(second_reservation["event_time_s"], 10.0)
        self.assertLess(
            first_release["event_time_s"],
            second_reservation["event_time_s"],
        )

    def test_simultaneous_arrivals_processed_by_request_id(self):
        requests = [
            make_request("REQ-B", arrival=0.0),
            make_request("REQ-A", arrival=0.0),
        ]

        dataset = make_dataset(requests=requests)

        result = run_scenario(
            dataset,
            "normal",
            RequestRequirementsPolicy(),
        )

        processed_ids = [
            decision["request_id"]
            for decision in result["decisions"]
        ]

        self.assertEqual(processed_ids, ["REQ-A", "REQ-B"])

    def test_capacity_regimes_have_independent_resource_states(self):
        requests = [make_request("REQ-001")]

        dataset = {
            "data_origin": "synthetic",
            "service_requests": copy.deepcopy(requests),
            "capacity_snapshots": [
                make_capacity("normal"),
                make_capacity("near_capacity"),
                make_capacity("overloaded"),
            ],
            "request_capacity_map": [],
            "sla_policies": {"eMBB": make_policy()},
        }

        for regime in ("normal", "near_capacity", "overloaded"):
            capacity = next(
                item
                for item in dataset["capacity_snapshots"]
                if item["capacity_status"] == regime
            )

            dataset["request_capacity_map"].append({
                "request_id": "REQ-001",
                "scenario_id": "SCENARIO-" + regime,
                "capacity_regime": regime,
                "capacity_snapshot_id": (
                    capacity["capacity_snapshot_id"]
                ),
            })

        original_capacities = copy.deepcopy(
            dataset["capacity_snapshots"]
        )

        result = run_simulation(
            dataset,
            policy=RequestRequirementsPolicy(),
            seed=42,
        )

        self.assertEqual(
            set(result["scenario_results"]),
            {"normal", "near_capacity", "overloaded"},
        )

        for regime in ("normal", "near_capacity", "overloaded"):
            scenario = result["scenario_results"][regime]

            self.assertEqual(
                scenario["summary"]["admitted_count"],
                1,
            )

        # The simulator must not mutate the input capacity snapshots.
        self.assertEqual(
            dataset["capacity_snapshots"],
            original_capacities,
        )

    def test_custom_admission_policy_supported(self):
        dataset = make_dataset()

        result = run_scenario(
            dataset,
            "normal",
            ReducedBandwidthPolicy(),
            seed=42,
        )

        self.assertEqual(
            result["policy_name"],
            "reduced_bandwidth",
        )
        self.assertEqual(
            result["decisions"][0]["admission_outcome"],
            "admitted",
        )
        self.assertEqual(
            result["decisions"][0]["proposed_allocation"][
                "bandwidth_mbps"
            ],
            40.0,
        )


if __name__ == "__main__":
    unittest.main()
