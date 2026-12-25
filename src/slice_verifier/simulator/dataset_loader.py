"""
Read-only loader and structural validator for frozen E1-E5 datasets.

Loads service requests, capacity snapshots, request-capacity mappings
and SLA policies from one generated seed directory.

Does not generate or modify dataset files.
"""

import csv
import json
import math
from pathlib import Path


EXPECTED_REGIMES = {
    "normal",
    "near_capacity",
    "overloaded",
}

EXPECTED_SERVICE_TYPES = {
    "eMBB",
    "URLLC",
    "mMTC",
}


def _read_csv(path):
    if not path.is_file():
        raise FileNotFoundError("Dataset file not found: {}".format(path))

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)

        if not reader.fieldnames:
            raise ValueError("CSV header is missing: {}".format(path))

        return list(reader)


def _number(value, field_name, positive=False, non_negative=False):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(
            "{} must be numeric; received {!r}".format(field_name, value)
        )

    if not math.isfinite(result):
        raise ValueError("{} must be finite".format(field_name))

    if positive and result <= 0:
        raise ValueError("{} must be positive".format(field_name))

    if non_negative and result < 0:
        raise ValueError("{} must be non-negative".format(field_name))

    return result


def _integer(value, field_name, minimum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise ValueError(
            "{} must be an integer; received {!r}".format(
                field_name, value
            )
        )

    if str(result) != str(value).strip():
        raise ValueError("{} must be an integer".format(field_name))

    if minimum is not None and result < minimum:
        raise ValueError(
            "{} must be at least {}".format(field_name, minimum)
        )

    return result


def _boolean(value, field_name):
    normalized = str(value).strip().lower()

    if normalized == "true":
        return True

    if normalized == "false":
        return False

    raise ValueError(
        "{} must contain true or false".format(field_name)
    )


def _parse_requests(rows):
    requests = []

    numeric_fields = {
        "arrival_time_s": False,
        "bandwidth_mbps": True,
        "compute_vcpu": True,
        "memory_gb": True,
        "latency_requirement_ms": True,
        "reliability_requirement": True,
        "duration_s": True,
    }

    required_fields = (
        "request_id",
        "tenant_id",
        "arrival_time_s",
        "service_type",
        "bandwidth_mbps",
        "compute_vcpu",
        "memory_gb",
        "latency_requirement_ms",
        "reliability_requirement",
        "priority",
        "duration_s",
        "isolation_level",
    )

    for index, row in enumerate(rows, start=2):
        for field in required_fields:
            if field not in row or row[field] is None or not row[field].strip():
                raise ValueError(
                    "Service request CSV row {} has missing {}".format(
                        index, field
                    )
                )

        request = dict(row)

        for field, positive in numeric_fields.items():
            request[field] = _number(
                row[field],
                "service request {}".format(field),
                positive=positive,
                non_negative=not positive,
            )

        request["priority"] = _integer(
            row["priority"],
            "service request priority",
            minimum=1,
        )

        if request["service_type"] not in EXPECTED_SERVICE_TYPES:
            raise ValueError(
                "Unknown service type: {}".format(request["service_type"])
            )

        if request["priority"] > 5:
            raise ValueError("Request priority cannot exceed 5")

        if not 0 < request["reliability_requirement"] <= 1:
            raise ValueError("Request reliability must be in (0, 1]")

        if request["isolation_level"] not in (
            "standard", "dedicated", "strict"
        ):
            raise ValueError("Invalid request isolation level")

        requests.append(request)

    return requests


def _parse_capacities(rows):
    capacities = []

    for row in rows:
        capacity = dict(row)

        capacity["timestamp_s"] = _number(
            row["timestamp_s"], "capacity timestamp", non_negative=True
        )

        for field in (
            "total_bandwidth_mbps",
            "total_compute_vcpu",
            "total_memory_gb",
        ):
            capacity[field] = _number(
                row[field], field, positive=True
            )

        for field in (
            "available_bandwidth_mbps",
            "available_compute_vcpu",
            "available_memory_gb",
            "baseline_latency_ms",
        ):
            capacity[field] = _number(
                row[field], field, non_negative=True
            )

        if capacity["capacity_status"] not in EXPECTED_REGIMES:
            raise ValueError(
                "Unknown capacity regime: {}".format(
                    capacity["capacity_status"]
                )
            )

        for resource in (
            "bandwidth_mbps",
            "compute_vcpu",
            "memory_gb",
        ):
            total = capacity["total_" + resource]
            available = capacity["available_" + resource]

            if available > total:
                raise ValueError(
                    "Available {} exceeds total capacity".format(resource)
                )

        capacities.append(capacity)

    return capacities


def _parse_mappings(rows):
    mappings = []

    for row in rows:
        for field in (
            "request_id",
            "scenario_id",
            "capacity_regime",
            "capacity_snapshot_id",
        ):
            if not row.get(field):
                raise ValueError(
                    "Request-capacity mapping missing {}".format(field)
                )

        if row["capacity_regime"] not in EXPECTED_REGIMES:
            raise ValueError(
                "Unknown mapped capacity regime: {}".format(
                    row["capacity_regime"]
                )
            )

        mappings.append(dict(row))

    return mappings


def _parse_policies(rows):
    policies = {}

    for row in rows:
        service_type = row["service_type"]

        if service_type not in EXPECTED_SERVICE_TYPES:
            raise ValueError(
                "Unknown SLA policy service type: {}".format(service_type)
            )

        if service_type in policies:
            raise ValueError(
                "Duplicate SLA policy for {}".format(service_type)
            )

        policy = dict(row)

        numeric_fields = (
            "minimum_bandwidth_mbps",
            "maximum_latency_ms",
            "minimum_reliability",
            "maximum_compute_vcpu",
            "maximum_memory_gb",
            "maximum_latency_relaxation_percent",
            "maximum_bandwidth_reduction_percent",
        )

        for field in numeric_fields:
            policy[field] = _number(
                row[field],
                "SLA policy {}".format(field),
                non_negative=True,
            )

        policy["allowed_isolation_levels"] = json.loads(
            row["allowed_isolation_levels"]
        )

        if not isinstance(policy["allowed_isolation_levels"], list):
            raise ValueError(
                "SLA allowed_isolation_levels must be a JSON list"
            )

        policy["counter_offer_allowed"] = _boolean(
            row["counter_offer_allowed"],
            "counter_offer_allowed",
        )

        policies[service_type] = policy

    if set(policies) != EXPECTED_SERVICE_TYPES:
        raise ValueError(
            "SLA policies must cover eMBB, URLLC and mMTC"
        )

    return policies


def validate_seed_dataset(dataset, expected_requests=300):
    """Validate cross-file consistency for one seed."""

    requests = dataset["service_requests"]
    capacities = dataset["capacity_snapshots"]
    mappings = dataset["request_capacity_map"]
    policies = dataset["sla_policies"]

    if len(requests) != expected_requests:
        raise ValueError(
            "Expected {} requests, found {}".format(
                expected_requests, len(requests)
            )
        )

    if len(mappings) != expected_requests:
        raise ValueError(
            "Expected {} mappings, found {}".format(
                expected_requests, len(mappings)
            )
        )

    if len(capacities) != 3:
        raise ValueError(
            "Expected three capacity snapshots, found {}".format(
                len(capacities)
            )
        )

    if {item["capacity_status"] for item in capacities} != EXPECTED_REGIMES:
        raise ValueError("Capacity snapshots must cover all three regimes")

    request_by_id = {}
    for request in requests:
        request_id = request["request_id"]

        if request_id in request_by_id:
            raise ValueError("Duplicate request ID: {}".format(request_id))

        request_by_id[request_id] = request

    capacity_by_id = {}
    for capacity in capacities:
        snapshot_id = capacity["capacity_snapshot_id"]

        if snapshot_id in capacity_by_id:
            raise ValueError(
                "Duplicate capacity snapshot ID: {}".format(snapshot_id)
            )

        capacity_by_id[snapshot_id] = capacity

    mapping_by_request = {}
    for mapping in mappings:
        request_id = mapping["request_id"]

        if request_id in mapping_by_request:
            raise ValueError(
                "Duplicate request mapping: {}".format(request_id)
            )

        mapping_by_request[request_id] = mapping

        if request_id not in request_by_id:
            raise ValueError(
                "Mapping references unknown request: {}".format(request_id)
            )

        snapshot_id = mapping["capacity_snapshot_id"]

        if snapshot_id not in capacity_by_id:
            raise ValueError(
                "Mapping references unknown capacity: {}".format(snapshot_id)
            )

        capacity = capacity_by_id[snapshot_id]

        if mapping["capacity_regime"] != capacity["capacity_status"]:
            raise ValueError(
                "Capacity regime mismatch for request {}".format(request_id)
            )

        service_type = request_by_id[request_id]["service_type"]

        if service_type not in policies:
            raise ValueError(
                "No SLA policy for service type {}".format(service_type)
            )

    if set(mapping_by_request) != set(request_by_id):
        raise ValueError("Request and mapping ID sets do not match")

    service_counts = {}
    regime_counts = {}

    for request_id, request in request_by_id.items():
        service_type = request["service_type"]
        regime = mapping_by_request[request_id]["capacity_regime"]

        service_counts[service_type] = (
            service_counts.get(service_type, 0) + 1
        )
        regime_counts[regime] = regime_counts.get(regime, 0) + 1

    if service_counts != {
        "eMBB": 100,
        "URLLC": 100,
        "mMTC": 100,
    }:
        raise ValueError(
            "Unexpected service-type distribution: {}".format(
                service_counts
            )
        )

    if regime_counts != {
        "normal": 100,
        "near_capacity": 100,
        "overloaded": 100,
    }:
        raise ValueError(
            "Unexpected capacity-regime distribution: {}".format(
                regime_counts
            )
        )

    return {
        "request_count": len(requests),
        "capacity_snapshot_count": len(capacities),
        "mapping_count": len(mappings),
        "policy_count": len(policies),
        "service_type_counts": service_counts,
        "capacity_regime_counts": regime_counts,
    }


def load_seed_dataset(data_root, seed, expected_requests=300):
    """Load and validate one frozen seed dataset."""

    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    seed_directory = Path(data_root) / "seed_{}".format(seed)

    requests = _parse_requests(
        _read_csv(seed_directory / "service_requests.csv")
    )

    capacities = _parse_capacities(
        _read_csv(seed_directory / "network_capacity_snapshots.csv")
    )

    mappings = _parse_mappings(
        _read_csv(seed_directory / "request_capacity_map.csv")
    )

    policies = _parse_policies(
        _read_csv(seed_directory / "sla_policies.csv")
    )

    dataset = {
        "seed": seed,
        "data_origin": "synthetic",
        "seed_directory": str(seed_directory),
        "service_requests": requests,
        "capacity_snapshots": capacities,
        "request_capacity_map": mappings,
        "sla_policies": policies,
    }

    dataset["validation_summary"] = validate_seed_dataset(
        dataset,
        expected_requests=expected_requests,
    )

    return dataset


def load_all_seed_datasets(
    data_root="data/generated",
    seeds=(42, 43, 44, 45, 46),
    expected_requests=300,
):
    """Load and validate all configured frozen seed datasets."""

    datasets = {}

    for seed in seeds:
        if seed in datasets:
            raise ValueError("Duplicate seed requested: {}".format(seed))

        datasets[seed] = load_seed_dataset(
            data_root=data_root,
            seed=seed,
            expected_requests=expected_requests,
        )

    return datasets
