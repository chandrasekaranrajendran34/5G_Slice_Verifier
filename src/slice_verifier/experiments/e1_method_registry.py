"""Common method registry and execution adapters for E1."""

from slice_verifier.experiments.batch_scheduler import BatchScheduler
from slice_verifier.experiments.a3_batch_scheduler import A3BatchScheduler
from slice_verifier.experiments.a5_agentic_method import A5AgenticMethod


class BatchArmAdapter:
    """Adapter for A1, A2 and A4 batch scheduling methods."""

    def __init__(self, arm_id, scheduler=None):
        if arm_id not in ("A1", "A2", "A4"):
            raise ValueError("Unsupported batch arm: {}".format(arm_id))
        self.arm_id = arm_id
        self.scheduler = scheduler or BatchScheduler()

    def run_batch(self, workload_items):
        records = self.scheduler.run(workload_items, self.arm_id)
        return _normalise_records(records, workload_items, self.arm_id)


class A3ArmAdapter:
    """Adapter for the A3 MILP batch scheduler."""

    def __init__(self, scheduler=None):
        self.arm_id = "A3"
        self.scheduler = scheduler or A3BatchScheduler()

    def run_batch(self, workload_items):
        records = self.scheduler.run(workload_items)
        return _normalise_records(records, workload_items, self.arm_id)


class A5ArmAdapter:
    """Per-request adapter for the current Coordinator-based A5."""

    def __init__(self, method=None):
        self.arm_id = "A5"
        self.method = method or A5AgenticMethod()

    def run_batch(self, workload_items):
        records = []

        for item in workload_items:
            result = self.method(
                request=item["request"],
                capacity_snapshot=item["capacity_snapshot"],
                sla_policy=item["sla_policy"],
                capacity_regime=item["capacity_regime"],
                seed=item["seed"],
            )
            if not isinstance(result, dict):
                raise TypeError("A5 method must return a dictionary")

            record = dict(result)
            record["seed"] = item["seed"]
            record["arm_id"] = self.arm_id
            records.append(record)

        return _normalise_records(records, workload_items, self.arm_id)


def _normalise_records(records, workload_items, arm_id):
    """Attach common identifiers without fabricating missing measurements."""

    if not isinstance(records, list):
        raise TypeError("{} scheduler must return a list".format(arm_id))

    expected = {}
    for item in workload_items:
        request_id = item["request"]["request_id"]
        if request_id in expected:
            raise ValueError("Duplicate workload request ID: {}".format(request_id))
        expected[request_id] = item["seed"]

    seen = set()
    normalised = []

    for source in records:
        if not isinstance(source, dict):
            raise TypeError("Scheduler record must be a dictionary")

        record = dict(source)
        request_id = record.get("request_id")

        if request_id not in expected:
            raise ValueError(
                "{} returned an unknown request ID: {!r}".format(
                    arm_id, request_id
                )
            )
        if request_id in seen:
            raise ValueError(
                "{} returned duplicate request ID: {}".format(arm_id, request_id)
            )

        seen.add(request_id)
        record["request_id"] = request_id
        record["seed"] = expected[request_id]
        record["arm_id"] = arm_id

        # Do not invent a latency value when the scheduler did not measure it.
        record.setdefault("decision_latency_ms", None)
        record.setdefault("performance_evidence_status", "unavailable")

        normalised.append(record)

    missing = set(expected) - seen
    if missing:
        raise ValueError(
            "{} omitted {} workload requests".format(arm_id, len(missing))
        )

    return normalised


def build_e1_method_registry():
    """Return factories compatible with ExperimentRunner's method_registry."""

    return {
        "A1": lambda: BatchArmAdapter("A1"),
        "A2": lambda: BatchArmAdapter("A2"),
        "A3": lambda: A3ArmAdapter(),
        "A4": lambda: BatchArmAdapter("A4"),
        "A5": lambda: A5ArmAdapter(),
    }


def build_e1_provider_method_registry():
    """Return the official E1 registry with real API-backed A5.

    The provider factory is imported lazily and instantiated only when
    the A5 arm is actually constructed. Existing test registries remain
    deterministic and do not require API credentials.
    """
    from slice_verifier.experiments.e1_provider_factory import (
        build_e1_provider_backed_a5,
    )

    return {
        "A1": lambda: BatchArmAdapter("A1"),
        "A2": lambda: BatchArmAdapter("A2"),
        "A3": lambda: A3ArmAdapter(),
        "A4": lambda: BatchArmAdapter("A4"),
        "A5": lambda: A5ArmAdapter(build_e1_provider_backed_a5()),
    }
