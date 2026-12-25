#!/usr/bin/env python3
"""Generate reproducible synthetic inputs for 5G_Slice_Verifier."""

import argparse
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


GENERATOR_VERSION = "1.0.0"

# Each row is a capacity regime; each column is a service type.
SERVICE_COUNTS = {
    "normal": {"eMBB": 34, "URLLC": 33, "mMTC": 33},
    "near_capacity": {"eMBB": 33, "URLLC": 34, "mMTC": 33},
    "overloaded": {"eMBB": 33, "URLLC": 33, "mMTC": 34},
}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sample_range(rng, bounds, integer=False):
    low, high = bounds
    if integer:
        return int(rng.integers(int(low), int(high) + 1))
    return round(float(rng.uniform(float(low), float(high))), 6)


def generate_seed(seed, config, config_path, output_root, force=False):
    rng = np.random.default_rng(seed)

    seed_dir = output_root / config["output"]["seed_directory_pattern"].format(seed=seed)

    if seed_dir.exists():
        if not force:
            raise FileExistsError(
                f"{seed_dir} already exists. Use --force only after "
                "reviewing and backing up existing data."
            )
        raise RuntimeError(
            "--force is intentionally disabled in this version. "
            "Move or archive existing data manually before regeneration."
        )

    seed_dir.mkdir(parents=True, exist_ok=False)

    network = config["network"]
    workload = config["workload"]
    services = config["services"]

    total = network["total_capacity"]
    network_id = network["network_id"]

    capacity_rows = []
    capacity_ids = {}

    latency_ranges = {
        "normal": [5, 20],
        "near_capacity": [15, 40],
        "overloaded": [30, 80],
    }

    for regime in workload["capacity_regimes"]:
        fractions = network["initial_available_capacity"][regime]

        available_bw = round(
            total["bandwidth_mbps"]
            * sample_range(rng, fractions["bandwidth_fraction"]), 6
        )
        available_cpu = round(
            total["compute_vcpu"]
            * sample_range(rng, fractions["compute_fraction"]), 6
        )
        available_memory = round(
            total["memory_gb"]
            * sample_range(rng, fractions["memory_fraction"]), 6
        )

        snapshot_id = f"S{seed}-CAP-{regime.upper()}"
        capacity_ids[regime] = snapshot_id

        capacity_rows.append({
            "capacity_snapshot_id": snapshot_id,
            "timestamp_s": 0.0,
            "network_id": network_id,
            "total_bandwidth_mbps": total["bandwidth_mbps"],
            "available_bandwidth_mbps": available_bw,
            "total_compute_vcpu": total["compute_vcpu"],
            "available_compute_vcpu": available_cpu,
            "total_memory_gb": total["memory_gb"],
            "available_memory_gb": available_memory,
            "baseline_latency_ms": sample_range(
                rng, latency_ranges[regime]
            ),
            "capacity_status": regime,
        })

    capacity_df = pd.DataFrame(capacity_rows)

    sla_rows = []
    for service_type in workload["service_types"]:
        policy = config["sla_policies"][service_type]
        sla_rows.append({
            "policy_id": policy["policy_id"],
            "service_type": service_type,
            "minimum_bandwidth_mbps": policy["minimum_bandwidth_mbps"],
            "maximum_latency_ms": policy["maximum_latency_ms"],
            "minimum_reliability": policy["minimum_reliability"],
            "maximum_compute_vcpu": policy["maximum_compute_vcpu"],
            "maximum_memory_gb": policy["maximum_memory_gb"],
            "allowed_isolation_levels": json.dumps(
                policy["allowed_isolation_levels"]
            ),
            "counter_offer_allowed": policy["counter_offer_allowed"],
            "maximum_latency_relaxation_percent":
                policy["maximum_latency_relaxation_percent"],
            "maximum_bandwidth_reduction_percent":
                policy["maximum_bandwidth_reduction_percent"],
        })

    sla_df = pd.DataFrame(sla_rows)

    request_rows = []
    mapping_rows = []

    arrival_duration = workload["arrival"]["duration_seconds"]

    for regime in workload["capacity_regimes"]:
        for service_type in workload["service_types"]:
            count = SERVICE_COUNTS[regime][service_type]
            service = services[service_type]

            arrivals = rng.uniform(0, arrival_duration, size=count)

            for arrival in arrivals:
                request_number = len(request_rows) + 1
                request_id = f"S{seed}-R{request_number:04d}"

                request_rows.append({
                    "request_id": request_id,
                    "tenant_id": f"TENANT-{int(rng.integers(1, 51)):03d}",
                    "arrival_time_s": round(float(arrival), 6),
                    "service_type": service_type,
                    "bandwidth_mbps": sample_range(
                        rng, service["bandwidth_mbps"]
                    ),
                    "compute_vcpu": sample_range(
                        rng, service["compute_vcpu"]
                    ),
                    "memory_gb": sample_range(
                        rng, service["memory_gb"]
                    ),
                    "latency_requirement_ms": sample_range(
                        rng, service["latency_requirement_ms"]
                    ),
                    "reliability_requirement": sample_range(
                        rng, service["reliability_requirement"]
                    ),
                    "priority": sample_range(
                        rng, service["priority"], integer=True
                    ),
                    "duration_s": sample_range(
                        rng, service["duration_s"], integer=True
                    ),
                    "isolation_level": str(
                        rng.choice(service["isolation_levels"])
                    ),
                })

                mapping_rows.append({
                    "request_id": request_id,
                    "scenario_id": f"S{seed}-{regime.upper()}",
                    "capacity_regime": regime,
                    "capacity_snapshot_id": capacity_ids[regime],
                })

    requests_df = pd.DataFrame(request_rows)
    mapping_df = pd.DataFrame(mapping_rows)

    # Sort each scenario by arrival time while retaining request mappings.
    combined = requests_df.merge(
        mapping_df, on="request_id", validate="one_to_one"
    )
    combined = combined.sort_values(
        ["scenario_id", "arrival_time_s", "request_id"]
    ).reset_index(drop=True)

    mapping_columns = [
        "request_id", "scenario_id",
        "capacity_regime", "capacity_snapshot_id"
    ]

    requests_df = combined[requests_df.columns.tolist()]
    mapping_df = combined[mapping_columns]

    # Input datasets only. No experiment outcomes are generated.
    requests_df.to_csv(seed_dir / config["output"]["request_file"], index=False)
    capacity_df.to_csv(
        seed_dir / config["output"]["capacity_file"], index=False
    )
    sla_df.to_csv(seed_dir / config["output"]["sla_policy_file"], index=False)
    mapping_df.to_csv(seed_dir / config["output"]["mapping_file"], index=False)

    service_counts = {
        str(k): int(v)
        for k, v in requests_df["service_type"].value_counts().items()
    }
    regime_counts = {
        str(k): int(v)
        for k, v in mapping_df["capacity_regime"].value_counts().items()
    }

    manifest = {
        "project": config["project"]["name"],
        "dataset_version": config["project"]["dataset_version"],
        "data_origin": "synthetic",
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "config_sha256": sha256_file(config_path),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__,
        "request_count": len(requests_df),
        "capacity_snapshot_count": len(capacity_df),
        "sla_policy_count": len(sla_df),
        "scenario_count": len(mapping_df["scenario_id"].unique()),
        "service_counts": service_counts,
        "capacity_regime_counts": regime_counts,
        "experiment_outputs_generated": False,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    with open(seed_dir / config["output"]["manifest_file"], "w") as handle:
        json.dump(manifest, handle, indent=2)

    print(
        f"Prepared seed {seed}: {len(requests_df)} requests, "
        f"{len(capacity_df)} capacity snapshots, "
        f"{len(sla_df)} SLA policies."
    )


def main():
    parser = argparse.ArgumentParser(
        description="Generate synthetic 5G slice workload input datasets."
    )
    parser.add_argument(
        "--config",
        default="configs/workload_generation.yaml"
    )
    parser.add_argument(
        "--output",
        default=None
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reserved; overwriting is disabled in this version."
    )
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.is_file():
        raise FileNotFoundError(f"Configuration not found: {config_path}")

    with open(config_path, "r") as handle:
        config = yaml.safe_load(handle)

    seeds = config["reproducibility"]["random_seeds"]
    output_value = args.output or config["output"]["root_directory"]
    output_root = Path(output_value)

    if config["project"]["data_origin"] != "synthetic":
        raise ValueError("This generator only supports synthetic data.")

    if sum(
        sum(counts.values()) for counts in SERVICE_COUNTS.values()
    ) != config["workload"]["requests_per_seed"]:
        raise ValueError("Service distribution does not match request count.")

    output_root.mkdir(parents=True, exist_ok=True)

    for seed in seeds:
        generate_seed(
            seed, config, config_path, output_root, force=args.force
        )

    print(
        f"Dataset preparation complete: {len(seeds)} seeds, "
        f"{len(seeds) * config['workload']['requests_per_seed']} requests."
    )


if __name__ == "__main__":
    main()
