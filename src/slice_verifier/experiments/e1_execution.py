import math
"""Matched-workload execution coordinator for E1.

This module does not launch experiments on import. Execution occurs only
when E1BatchExecutor.run_seed() is explicitly called.
"""

from slice_verifier.experiments.e1_method_registry import (
    build_e1_method_registry,
)
from slice_verifier.experiments.workload_context import WorkloadContext


class E1BatchExecutor:
    def __init__(
        self,
        data_root="data/generated",
        method_registry=None,
        expected_requests=300,
    ):
        self.data_root = data_root
        self.method_registry = (
            method_registry if method_registry is not None
            else build_e1_method_registry()
        )
        self.expected_requests = expected_requests

    def load_seed_workload(self, seed):
        context = WorkloadContext.load(
            self.data_root,
            seed,
            expected_requests=self.expected_requests,
        )
        items = list(context.iter_requests())

        if len(items) != self.expected_requests:
            raise ValueError(
                "Seed {} has {} requests; expected {}".format(
                    seed, len(items), self.expected_requests
                )
            )

        request_ids = [item["request"]["request_id"] for item in items]
        if len(request_ids) != len(set(request_ids)):
            raise ValueError("Duplicate request IDs in seed {}".format(seed))

        return items

    @staticmethod
    def _validate_record(record, arm_id, seed):
        """Validate a normalised E1 decision record."""
        if not isinstance(record, dict):
            raise TypeError("Decision record must be a dictionary")

        decision = record.get("decision")
        valid = ("admit", "reject", "counter_offer", "not_evaluated")

        if decision not in valid:
            raise ValueError(
                "{} returned an unsupported decision: {!r}".format(
                    arm_id, decision
                )
            )

        if decision == "not_evaluated":
            if arm_id != "A3" or not record.get("solver_status"):
                raise ValueError(
                    "not_evaluated requires an A3 solver status"
                )

        latency = record.get("decision_latency_ms")
        if latency is not None:
            if (
                isinstance(latency, bool)
                or not isinstance(latency, (int, float))
                or not math.isfinite(latency)
                or latency < 0
            ):
                raise ValueError(
                    "Invalid decision latency for {}".format(
                        record.get("request_id")
                    )
                )

        if record.get("seed") != seed:
            raise ValueError("incorrect seed in decision record")

        if record.get("arm_id") != arm_id:
            raise ValueError("incorrect arm ID in decision record")

        if arm_id == "A5":
            if record.get("llm_driven") is not True:
                raise ValueError("A5 must be genuinely LLM-driven")

            if record.get("api_execution") is not True:
                raise ValueError("A5 must confirm real API execution")

            if record.get("provider") != "openai_compatible":
                raise ValueError("A5 requires the approved API provider")

            model = record.get("model")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("A5 must record its actual model")

            usage = record.get("llm_usage")
            if not isinstance(usage, dict):
                raise ValueError("A5 must record API token usage")

            if (
                isinstance(usage.get("llm_calls"), bool)
                or not isinstance(usage.get("llm_calls"), int)
                or usage["llm_calls"] <= 0
            ):
                raise ValueError("A5 must record at least one API call")

            for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
                value = usage.get(field)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or value < 0
                ):
                    raise ValueError(
                        "A5 has invalid or missing {} usage".format(field)
                    )

            if usage["total_tokens"] != (
                usage["prompt_tokens"] + usage["completion_tokens"]
            ):
                raise ValueError("A5 total token accounting mismatch")

            if record.get("input_tokens") != usage["prompt_tokens"]:
                raise ValueError("A5 input token provenance mismatch")

            if record.get("output_tokens") != usage["completion_tokens"]:
                raise ValueError("A5 output token provenance mismatch")

        return record

    def run_seed(self, seed, arm_ids=None):
        """Execute selected arms on the same in-memory workload.

        This method does not persist results or modify input datasets.
        """
        selected = (
            list(arm_ids)
            if arm_ids is not None
            else list(self.method_registry)
        )

        if not selected:
            raise ValueError("No E1 arms selected")

        if len(selected) != len(set(selected)):
            raise ValueError("Duplicate E1 arm IDs")

        unknown = set(selected) - set(self.method_registry)
        if unknown:
            raise ValueError(
                "Unknown E1 arms: {}".format(sorted(unknown))
            )

        items = self.load_seed_workload(seed)
        expected_ids = {
            item["request"]["request_id"] for item in items
        }

        results = {}

        for arm_id in selected:
            method = self.method_registry[arm_id]()
            run_batch = getattr(method, "run_batch", None)

            if not callable(run_batch):
                raise TypeError(
                    "{} does not expose run_batch()".format(arm_id)
                )

            records = run_batch(items)

            if not isinstance(records, list):
                raise TypeError(
                    "{} returned a non-list result".format(arm_id)
                )

            actual_ids = [
                record.get("request_id")
                for record in records
                if isinstance(record, dict)
            ]

            if len(actual_ids) != len(records):
                raise TypeError(
                    "{} returned a non-dictionary record".format(arm_id)
                )

            if len(actual_ids) != len(set(actual_ids)):
                raise ValueError(
                    "{} returned duplicate request IDs".format(arm_id)
                )

            if set(actual_ids) != expected_ids:
                missing = expected_ids - set(actual_ids)
                extra = set(actual_ids) - expected_ids
                raise ValueError(
                    "{} workload mismatch: missing={}, extra={}".format(
                        arm_id, len(missing), len(extra)
                    )
                )

            for record in records:
                self._validate_record(record, arm_id, seed)

            results[arm_id] = records

        return {
            "seed": seed,
            "request_count": len(items),
            "matched_workloads": True,
            "arms": results,
        }
