"""Shared controlled experiment execution framework for E1-E5."""

import json
import math
import os
import tempfile
import time
from datetime import datetime, timezone

import yaml

from slice_verifier.evaluation.metrics import (
    calculate_run_metrics,
    aggregate_run_metrics,
)
from slice_verifier.experiments.workload_context import WorkloadContext


VALID_EXPERIMENTS = {"E1", "E2", "E3", "E4", "E5"}
VALID_DECISIONS = {"admit", "reject", "counter_offer"}


class ExperimentConfigurationError(ValueError):
    pass


class ExperimentExecutionError(RuntimeError):
    pass


def load_experiment_config(config_path):
    with open(config_path, "r") as handle:
        config = yaml.safe_load(handle)

    if not isinstance(config, dict):
        raise ExperimentConfigurationError("Configuration must be a mapping")

    experiment = config.get("experiment")
    reproducibility = config.get("reproducibility")
    arms = config.get("comparison_arms")
    simulation = config.get("simulation")
    outputs = config.get("outputs")

    if not all(isinstance(value, dict) for value in (
        experiment, reproducibility, simulation, outputs
    )):
        raise ExperimentConfigurationError(
            "Missing or invalid experiment configuration sections"
        )

    if experiment.get("id") not in VALID_EXPERIMENTS:
        raise ExperimentConfigurationError("Unsupported experiment ID")

    seeds = reproducibility.get("seeds")
    if (
        not isinstance(seeds, list)
        or not seeds
        or any(type(seed) is not int for seed in seeds)
        or len(set(seeds)) != len(seeds)
    ):
        raise ExperimentConfigurationError("Invalid seed list")

    if reproducibility.get("matched_workloads") is not True:
        raise ExperimentConfigurationError(
            "Matched workloads must be enabled"
        )

    if simulation.get("request_count_per_seed") != 300:
        raise ExperimentConfigurationError(
            "Expected 300 requests per seed"
        )

    if not isinstance(arms, list) or not arms:
        raise ExperimentConfigurationError("comparison_arms must be non-empty")

    arm_ids = set()
    for arm in arms:
        if not isinstance(arm, dict):
            raise ExperimentConfigurationError("Invalid comparison arm")

        arm_id = arm.get("id")
        if not isinstance(arm_id, str) or not arm_id:
            raise ExperimentConfigurationError("Comparison arm needs an ID")

        if arm_id in arm_ids:
            raise ExperimentConfigurationError("Duplicate comparison arm ID")

        if type(arm.get("enabled")) is not bool:
            raise ExperimentConfigurationError(
                "Comparison arm enabled must be boolean"
            )

        arm_ids.add(arm_id)

    if not any(arm["enabled"] for arm in arms):
        raise ExperimentConfigurationError("No enabled comparison arms")

    if not isinstance(outputs.get("root_directory"), str):
        raise ExperimentConfigurationError("Missing output directory")

    return config


class ExperimentRunner:

    def __init__(
        self,
        config,
        data_root="data/generated",
        method_registry=None,
        output_root=None,
    ):
        self.config = (
            load_experiment_config(config)
            if isinstance(config, str)
            else config
        )

        self.data_root = data_root
        self.method_registry = method_registry or {}
        self.output_root = output_root or self.config["outputs"][
            "root_directory"
        ]

        self.experiment_id = self.config["experiment"]["id"]
        self.seeds = self.config["reproducibility"]["seeds"]
        self.expected_requests = self.config["simulation"][
            "request_count_per_seed"
        ]

        self.enabled_arms = [
            arm for arm in self.config["comparison_arms"]
            if arm["enabled"]
        ]

    def _validate_methods(self):
        missing = []
        for arm in self.enabled_arms:
            method = self.method_registry.get(arm["id"])
            if not (
                callable(method)
                or callable(getattr(method, "run_batch", None))
            ):
                missing.append(arm["id"])

        if missing:
            raise ExperimentConfigurationError(
                "Missing callable method implementations: {}".format(
                    ", ".join(missing)
                )
            )

    def _execute_batch(self, method, items, arm_id, seed):
        """Execute and validate one complete arm/seed batch."""
        from .batch_execution import validate_batch_records

        records = []
        errors = []
        outcomes = []

        try:
            batch_records = method.run_batch(items)

            validate_batch_records(
                batch_records,
                items,
                arm_id,
                seed,
            )

            records_by_id = {
                record["request_id"]: record
                for record in batch_records
            }

            ordered_records = [
                records_by_id[item["request"]["request_id"]]
                for item in items
            ]

            records.extend(ordered_records)
            outcomes.extend(
                (record["request_id"], record["decision"])
                for record in ordered_records
            )

        except Exception as exc:
            for item in items:
                request = item.get("request", {})
                request_id = request.get("request_id")

                errors.append({
                    "request_id": request_id,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                })
                outcomes.append((request_id, "error"))

        return records, errors, outcomes

    def run(self, dry_run=True):
        if dry_run:
            return {
                "status": "validated_plan",
                "plan": {
                    "experiment_id": self.experiment_id,
                    "seeds": list(self.seeds),
                    "enabled_arms": [
                        arm["id"] for arm in self.enabled_arms
                    ],
                    "requests_per_seed": self.expected_requests,
                    "matched_workloads": True,
                    "dry_run": True,
                },
            }

        self._validate_methods()

        if os.path.exists(self.output_root):
            raise ExperimentExecutionError(
                "Output directory already exists: {}".format(
                    self.output_root
                )
            )

        os.makedirs(self.output_root)

        all_run_metrics = []
        arm_request_orders = {}
        arm_execution_totals = {
            arm["id"]: {
                "attempted_requests": 0,
                "completed_requests": 0,
                "execution_error_count": 0,
            }
            for arm in self.enabled_arms
        }
        any_errors = False

        try:
            for seed in self.seeds:
                context = WorkloadContext.load(
                    self.data_root,
                    seed,
                    expected_requests=self.expected_requests,
                )

                items = list(context.iter_requests())
                expected_ids = [
                    item["request"]["request_id"] for item in items
                ]

                if len(expected_ids) != self.expected_requests:
                    raise ExperimentExecutionError(
                        "Unexpected workload size for seed {}".format(seed)
                    )

                if len(set(expected_ids)) != len(expected_ids):
                    raise ExperimentExecutionError(
                        "Duplicate workload request IDs for seed {}".format(
                            seed
                        )
                    )

                for arm in self.enabled_arms:
                    arm_id = arm["id"]
                    method = self.method_registry[arm_id]

                    records = []
                    errors = []
                    outcomes = []

                    if callable(getattr(method, 'run_batch', None)):
                        records, errors, outcomes = self._execute_batch(
                            method, items, arm_id, seed
                        )
                    else:
                        for item in items:
                            request = item["request"]
                            request_id = request["request_id"]
                            started = time.perf_counter()

                            try:
                                decision = method(
                                    request=request,
                                    capacity_snapshot=item["capacity_snapshot"],
                                    sla_policy=item["sla_policy"],
                                    capacity_regime=item["capacity_regime"],
                                    seed=seed,
                                )

                                elapsed_ms = (
                                    time.perf_counter() - started
                                ) * 1000.0

                                if not isinstance(decision, dict):
                                    raise TypeError(
                                        "Method must return a dictionary"
                                    )

                                record = dict(decision)

                                if record.get("decision") not in VALID_DECISIONS:
                                    raise ValueError(
                                        "Invalid decision value"
                                    )

                                if (
                                    record.get("request_id", request_id)
                                    != request_id
                                ):
                                    raise ValueError("Request ID mismatch")

                                record["request_id"] = request_id
                                record["decision_latency_ms"] = (
                                    record.get("decision_latency_ms", elapsed_ms)
                                )

                                latency = record["decision_latency_ms"]
                                if latency is not None and (
                                    isinstance(latency, bool)
                                    or not isinstance(latency, (int, float))
                                    or not math.isfinite(latency)
                                    or latency < 0
                                ):
                                    raise ValueError("Invalid decision latency")

                                record["seed"] = seed
                                record["arm_id"] = arm_id

                                records.append(record)
                                outcomes.append((request_id, "success"))

                            except Exception as exc:
                                errors.append({
                                    "request_id": request_id,
                                    "error_type": type(exc).__name__,
                                    "error": str(exc),
                                })
                                outcomes.append((request_id, "error"))

                    outcome_ids = [item[0] for item in outcomes]

                    if outcome_ids != expected_ids:
                        raise ExperimentExecutionError(
                            "Outcome completeness/order failure for {}".format(
                                arm_id
                            )
                        )

                    if len(records) + len(errors) != self.expected_requests:
                        raise ExperimentExecutionError(
                            "Incomplete outcome count for {}".format(arm_id)
                        )

                    execution_totals = arm_execution_totals[arm_id]
                    execution_totals["attempted_requests"] += len(items)
                    execution_totals["completed_requests"] += len(records)
                    execution_totals["execution_error_count"] += len(errors)

                    if arm_id not in arm_request_orders:
                        arm_request_orders[arm_id] = {}

                    arm_request_orders[arm_id][seed] = expected_ids

                    if records:
                        metrics = calculate_run_metrics(records)
                        all_run_metrics.append({
                            "seed": seed,
                            "arm_id": arm_id,
                            "metrics": metrics,
                        })
                    else:
                        metrics = None

                    any_errors = any_errors or bool(errors)

                    run_data = {
                        "metadata": {
                            "experiment_id": self.experiment_id,
                            "seed": seed,
                            "arm_id": arm_id,
                            "expected_requests": self.expected_requests,
                            "attempted_requests": len(items),
                            "completed_requests": len(records),
                            "error_count": len(errors),
                            "metrics": metrics,
                        },
                        "records": records,
                        "errors": errors,
                    }

                    self._write_json(
                        os.path.join(
                            self.output_root,
                            "run_{}_{}.json".format(seed, arm_id),
                        ),
                        run_data,
                    )

            aggregate = {}
            for arm in self.enabled_arms:
                arm_runs = [
                    item["metrics"]
                    for item in all_run_metrics
                    if item["arm_id"] == arm["id"]
                ]
                arm_id = arm["id"]
                arm_aggregate = aggregate_run_metrics(arm_runs)
                execution_totals = arm_execution_totals[arm_id]

                attempted = execution_totals["attempted_requests"]
                evaluated = arm_aggregate["evaluated_request_count"]

                arm_aggregate.update(execution_totals)
                arm_aggregate["total_requests"] = attempted
                arm_aggregate["evaluation_coverage"] = (
                    float(evaluated) / attempted if attempted else None
                )

                aggregate[arm_id] = arm_aggregate

            summary = {
                "experiment_id": self.experiment_id,
                "created_utc": datetime.now(
                    timezone.utc
                ).isoformat(),
                "seeds": list(self.seeds),
                "arms": [arm["id"] for arm in self.enabled_arms],
                "aggregate_metrics": aggregate,
                "execution_status": (
                    "completed_with_errors" if any_errors else "completed"
                ),
            }

            self._write_json(
                os.path.join(self.output_root, "aggregate_metrics.json"),
                summary,
            )

            return {
                "status": summary["execution_status"],
                "summary": summary,
            }

        except Exception as exc:
            self._write_json(
                os.path.join(self.output_root, "execution_failure.json"),
                {
                    "experiment_id": self.experiment_id,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "timestamp_utc": datetime.now(
                        timezone.utc
                    ).isoformat(),
                },
            )
            raise

    @staticmethod
    def _write_json(path, value):
        directory = os.path.dirname(path)
        fd, temporary_path = tempfile.mkstemp(
            prefix=".experiment_",
            suffix=".tmp",
            dir=directory,
        )

        try:
            with os.fdopen(fd, "w") as handle:
                json.dump(value, handle, indent=2, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())

            os.replace(temporary_path, path)

        except Exception:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)
            raise
