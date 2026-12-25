#!/usr/bin/env python3
"""Validate generated synthetic datasets for 5G_Slice_Verifier."""

import argparse
import json
import hashlib
import sys
from pathlib import Path

import pandas as pd
import yaml
from jsonschema import Draft202012Validator


EXPECTED_DISTRIBUTION = {
    "normal": {"eMBB": 34, "URLLC": 33, "mMTC": 33},
    "near_capacity": {"eMBB": 33, "URLLC": 34, "mMTC": 33},
    "overloaded": {"eMBB": 33, "URLLC": 33, "mMTC": 34},
}


def load_json(path):
    with path.open() as handle:
        return json.load(handle)


def load_schema(path):
    schema = load_json(path)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_record(record, validator, label):
    errors = sorted(
        validator.iter_errors(record),
        key=lambda error: list(error.absolute_path)
    )

    if errors:
        details = "; ".join(
            f"{list(error.absolute_path)}: {error.message}"
            for error in errors
        )
        raise ValueError(f"{label}: {details}")


def csv_records(path, schema_name):
    df = pd.read_csv(path)

    if df.empty:
        raise ValueError(f"{path}: CSV is empty")

    records = df.to_dict(orient="records")

    if schema_name == "sla_policy.schema.json":
        for record in records:
            record["allowed_isolation_levels"] = json.loads(
                record["allowed_isolation_levels"]
            )
            record["counter_offer_allowed"] = (
                str(record["counter_offer_allowed"]).lower() == "true"
            )

    return df, records


def check_capacity(capacity_df):
    resource_pairs = [
        ("available_bandwidth_mbps", "total_bandwidth_mbps"),
        ("available_compute_vcpu", "total_compute_vcpu"),
        ("available_memory_gb", "total_memory_gb"),
    ]

    for available, total in resource_pairs:
        if (capacity_df[available] > capacity_df[total]).any():
            raise ValueError(
                f"Capacity violation: {available} exceeds {total}"
            )


def validate_seed(seed_dir, seed, config, schema_dir, config_path):
    output = config["output"]

    request_df, request_records = csv_records(
        seed_dir / output["request_file"],
        "service_request.schema.json"
    )

    capacity_df, capacity_records = csv_records(
        seed_dir / output["capacity_file"],
        "network_capacity.schema.json"
    )

    sla_df, sla_records = csv_records(
        seed_dir / output["sla_policy_file"],
        "sla_policy.schema.json"
    )

    mapping_df = pd.read_csv(
        seed_dir / output["mapping_file"]
    )

    request_validator = load_schema(
        schema_dir / "service_request.schema.json"
    )
    capacity_validator = load_schema(
        schema_dir / "network_capacity.schema.json"
    )
    sla_validator = load_schema(
        schema_dir / "sla_policy.schema.json"
    )

    for i, record in enumerate(request_records):
        validate_record(
            record, request_validator, f"Request row {i + 1}"
        )

    for i, record in enumerate(capacity_records):
        validate_record(
            record, capacity_validator, f"Capacity row {i + 1}"
        )

    for i, record in enumerate(sla_records):
        validate_record(
            record, sla_validator, f"SLA row {i + 1}"
        )

    expected_requests = config["workload"]["requests_per_seed"]

    if len(request_df) != expected_requests:
        raise ValueError(
            f"Seed {seed}: expected {expected_requests} requests, "
            f"found {len(request_df)}"
        )

    if request_df["request_id"].duplicated().any():
        raise ValueError(f"Seed {seed}: duplicate request IDs")

    if len(capacity_df) != 3:
        raise ValueError(
            f"Seed {seed}: expected three capacity snapshots"
        )

    if len(sla_df) != 3:
        raise ValueError(f"Seed {seed}: expected three SLA policies")

    check_capacity(capacity_df)

    if mapping_df["request_id"].duplicated().any():
        raise ValueError(f"Seed {seed}: duplicate mapping request IDs")

    if set(mapping_df["request_id"]) != set(request_df["request_id"]):
        raise ValueError(
            f"Seed {seed}: request-to-capacity mapping mismatch"
        )

    if not set(mapping_df["capacity_snapshot_id"]).issubset(
        set(capacity_df["capacity_snapshot_id"])
    ):
        raise ValueError(f"Seed {seed}: unknown capacity snapshot mapping")

    # Verify that each capacity regime maps to its own snapshot.
    regime_to_snapshot = dict(zip(
        capacity_df["capacity_status"],
        capacity_df["capacity_snapshot_id"]
    ))

    if len(regime_to_snapshot) != len(capacity_df):
        raise ValueError(
            f"Seed {seed}: duplicate or missing capacity regimes"
        )

    for row in mapping_df.itertuples(index=False):
        expected_snapshot = regime_to_snapshot.get(row.capacity_regime)

        if row.capacity_snapshot_id != expected_snapshot:
            raise ValueError(
                f"Seed {seed}: incorrect snapshot mapping for "
                f"request {row.request_id}, regime {row.capacity_regime}"
            )

    if len(mapping_df) != len(request_df):
        raise ValueError(f"Seed {seed}: mapping row count mismatch")

    if set(mapping_df["capacity_regime"]) != set(
        config["workload"]["capacity_regimes"]
    ):
        raise ValueError(f"Seed {seed}: unexpected capacity regimes")

    combined = request_df.merge(
        mapping_df, on="request_id", validate="one_to_one"
    )

    if not (combined["service_type"].isin(
        config["workload"]["service_types"]
    )).all():
        raise ValueError(f"Seed {seed}: invalid service type")

    for regime, service_counts in EXPECTED_DISTRIBUTION.items():
        regime_rows = combined[
            combined["capacity_regime"] == regime
        ]

        if len(regime_rows) != sum(service_counts.values()):
            raise ValueError(
                f"Seed {seed}: incorrect count for regime {regime}"
            )

        actual = regime_rows["service_type"].value_counts().to_dict()

        for service_type, expected in service_counts.items():
            if actual.get(service_type, 0) != expected:
                raise ValueError(
                    f"Seed {seed}: {regime}/{service_type} "
                    f"expected {expected}, got {actual.get(service_type, 0)}"
                )

    for service_type in config["workload"]["service_types"]:
        actual = int(
            (request_df["service_type"] == service_type).sum()
        )
        if actual != 100:
            raise ValueError(
                f"Seed {seed}: {service_type} expected 100, got {actual}"
            )

    manifest = load_json(seed_dir / output["manifest_file"])

    if manifest.get("data_origin") != "synthetic":
        raise ValueError(f"Seed {seed}: incorrect provenance")

    if manifest.get("seed") != seed:
        raise ValueError(f"Seed {seed}: manifest seed mismatch")

    if manifest.get("generator_version") != "1.0.0":
        raise ValueError(f"Seed {seed}: generator version mismatch")

    expected_hash = hashlib.sha256(config_path.read_bytes()).hexdigest()
    if manifest.get("config_sha256") != expected_hash:
        raise ValueError(f"Seed {seed}: configuration SHA-256 mismatch")

    if manifest.get("request_count") != expected_requests:
        raise ValueError(f"Seed {seed}: manifest request count mismatch")

    if manifest.get("capacity_snapshot_count") != len(capacity_df):
        raise ValueError(f"Seed {seed}: manifest capacity count mismatch")

    if manifest.get("sla_policy_count") != len(sla_df):
        raise ValueError(f"Seed {seed}: manifest SLA count mismatch")

    if manifest.get("scenario_count") != mapping_df["scenario_id"].nunique():
        raise ValueError(f"Seed {seed}: manifest scenario count mismatch")

    expected_service_counts = {
        str(key): int(value)
        for key, value in request_df["service_type"].value_counts().items()
    }
    if manifest.get("service_counts") != expected_service_counts:
        raise ValueError(f"Seed {seed}: manifest service counts mismatch")

    expected_regime_counts = {
        str(key): int(value)
        for key, value in mapping_df["capacity_regime"].value_counts().items()
    }
    if manifest.get("capacity_regime_counts") != expected_regime_counts:
        raise ValueError(f"Seed {seed}: manifest regime counts mismatch")

    if manifest.get("experiment_outputs_generated") is not False:
        raise ValueError(
            f"Seed {seed}: unexpected experiment output declaration"
        )

    print(
        f"PASS seed {seed}: {len(request_df)} requests, "
        f"{len(capacity_df)} capacity snapshots, "
        f"{len(sla_df)} SLA policies, mappings valid"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Validate synthetic 5G slicing input datasets."
    )
    parser.add_argument(
        "--config",
        default="configs/workload_generation.yaml"
    )
    parser.add_argument(
        "--schema-dir",
        default="data/schemas"
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Override generated dataset root directory"
    )
    args = parser.parse_args()

    config_path = Path(args.config)
    config = yaml.safe_load(config_path.read_text())

    root = Path(
        args.output or config["output"]["root_directory"]
    )
    schema_dir = Path(args.schema_dir)

    for seed in config["reproducibility"]["random_seeds"]:
        seed_dir = root / config["output"][
            "seed_directory_pattern"
        ].format(seed=seed)

        if not seed_dir.is_dir():
            raise FileNotFoundError(
                f"Dataset directory not found: {seed_dir}"
            )

        validate_seed(seed_dir, seed, config, schema_dir, config_path)

    print(
        "\nPASS: All generated seed datasets passed validation."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
