"""Common evaluation metrics for E1-E5."""

import math
import statistics
from collections import Counter


VALID_DECISIONS = {"admit", "reject", "counter_offer"}


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    return None


def calculate_run_metrics(records):
    """Calculate metrics for one experiment arm and one seed."""

    records = list(records)
    total = len(records)

    if total == 0:
        raise ValueError("records must not be empty")

    decisions = []
    for record in records:
        decision = record.get("decision")
        if decision not in VALID_DECISIONS and decision != "not_evaluated":
            raise ValueError("Invalid or missing decision: {!r}".format(
                decision
            ))
        decisions.append(decision)

    counts = Counter(decisions)
    admitted = counts["admit"]
    rejected = counts["reject"]
    counter_offers = counts["counter_offer"]
    evaluated_total = admitted + rejected + counter_offers
    not_evaluated = counts["not_evaluated"]

    # Only explicitly supplied evidence is used.
    sla_values = [
        record["sla_satisfied"]
        for record in records
        if isinstance(record.get("sla_satisfied"), bool)
    ]

    violation_values = [
        record["constraint_violation"]
        for record in records
        if isinstance(record.get("constraint_violation"), bool)
    ]

    latency_values = [
        value for value in (
            _number(record.get("decision_latency_ms"))
            for record in records
        )
        if value is not None
    ]

    utilization_values = [
        value for value in (
            _number(record.get("resource_utilization"))
            for record in records
        )
        if value is not None
    ]

    input_tokens = [
        value for value in (
            _number(record.get("input_tokens"))
            for record in records
        )
        if value is not None
    ]

    output_tokens = [
        value for value in (
            _number(record.get("output_tokens"))
            for record in records
        )
        if value is not None
    ]

    def mean_or_none(values):
        return statistics.mean(values) if values else None

    return {
        "request_count": total,
        "admitted_requests": admitted,
        "rejected_requests": rejected,
        "counter_offer_requests": counter_offers,
        "admission_ratio": admitted / evaluated_total if evaluated_total else None,
        "rejection_rate": rejected / evaluated_total if evaluated_total else None,
        "counter_offer_rate": counter_offers / evaluated_total if evaluated_total else None,
        "sla_satisfaction": (
            sum(sla_values) / len(sla_values) if sla_values else None
        ),
        "sla_evidence_count": len(sla_values),
        "constraint_violation_rate": (
            sum(violation_values) / len(violation_values)
            if violation_values else None
        ),
        "constraint_evidence_count": len(violation_values),
        "mean_decision_latency_ms": mean_or_none(latency_values),
        "latency_measurement_count": len(latency_values),
        "mean_resource_utilization": mean_or_none(utilization_values),
        "resource_measurement_count": len(utilization_values),
        "total_input_tokens": sum(input_tokens) if input_tokens else None,
        "total_output_tokens": sum(output_tokens) if output_tokens else None,
        "token_measurement_count": min(
            len(input_tokens), len(output_tokens)
        ),
        "evaluated_request_count": evaluated_total,
        "not_evaluated_requests": not_evaluated,
    }


def aggregate_values(values, confidence=0.95):
    """Aggregate independent run-level values with a t-based CI."""

    clean = [
        value for value in (_number(v) for v in values)
        if value is not None
    ]

    if not clean:
        return {
            "n": 0,
            "mean": None,
            "standard_deviation": None,
            "confidence_interval": None,
        }

    mean = statistics.mean(clean)
    sd = statistics.stdev(clean) if len(clean) > 1 else None

    # t critical values for the five-seed design.
    # General approximation is deliberately not substituted for
    # an exact small-sample t critical value.
    t_critical = {
        0.90: {2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015},
        0.95: {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571},
        0.99: {2: 9.925, 3: 5.841, 4: 4.604, 5: 4.032},
    }

    ci = None
    if sd is not None and len(clean) >= 2:
        critical = t_critical.get(confidence, {}).get(len(clean))
        if critical is not None:
            margin = critical * sd / math.sqrt(len(clean))
            ci = [mean - margin, mean + margin]

    return {
        "n": len(clean),
        "mean": mean,
        "standard_deviation": sd,
        "confidence_interval": ci,
    }


def aggregate_run_metrics(run_metrics):
    """Aggregate run-level metrics across seeds."""

    metric_names = (
        "admission_ratio",
        "rejection_rate",
        "counter_offer_rate",
        "sla_satisfaction",
        "constraint_violation_rate",
        "mean_decision_latency_ms",
        "mean_resource_utilization",
    )

    return {
        name: aggregate_values(
            [run.get(name) for run in run_metrics]
        )
        for name in metric_names
    }

# A3_REQUEST_LEVEL_AGGREGATION_V1
# Preserve existing per-run and statistical calculations while exposing
# request-level totals across experiment runs.

_calculate_run_metrics_base = calculate_run_metrics
_aggregate_run_metrics_base = aggregate_run_metrics


def calculate_run_metrics(records):
    records = list(records)
    result = _calculate_run_metrics_base(records)

    solver_status_counts = {}
    for record in records:
        status = record.get("solver_status")
        if status is not None:
            solver_status_counts[status] = (
                solver_status_counts.get(status, 0) + 1
            )

    result["solver_status_counts"] = solver_status_counts
    return result


def aggregate_run_metrics(run_metrics):
    """Aggregate run-level metrics across seeds.

    Rate and mean metrics retain their run-level statistical treatment.
    Count and token fields are summed across runs.
    """

    run_metrics = list(run_metrics)

    metric_names = (
        "admission_ratio",
        "rejection_rate",
        "counter_offer_rate",
        "sla_satisfaction",
        "constraint_violation_rate",
        "mean_decision_latency_ms",
        "mean_resource_utilization",
    )

    result = {
        name: aggregate_values(
            [run.get(name) for run in run_metrics]
        )
        for name in metric_names
    }

    count_fields = (
        "request_count",
        "evaluated_request_count",
        "not_evaluated_requests",
        "admitted_requests",
        "rejected_requests",
        "counter_offer_requests",
        "token_measurement_count",
    )

    totals = {
        field: sum(int(run.get(field) or 0) for run in run_metrics)
        for field in count_fields
    }

    result.update(totals)

    result["total_requests"] = totals["request_count"]

    evaluated = totals["evaluated_request_count"]
    admitted = totals["admitted_requests"]
    total = totals["request_count"]

    result["overall_admission_ratio"] = (
        float(admitted) / evaluated if evaluated else None
    )
    result["evaluation_coverage"] = (
        float(evaluated) / total if total else None
    )

    for field in ("total_input_tokens", "total_output_tokens"):
        values = [
            _number(run.get(field))
            for run in run_metrics
            if _number(run.get(field)) is not None
        ]
        result[field] = sum(values) if values else None

    status_totals = {}
    for run in run_metrics:
        for status, count in (
            run.get("solver_status_counts") or {}
        ).items():
            status_totals[status] = (
                status_totals.get(status, 0) + int(count)
            )

    result["solver_status_counts"] = status_totals
    return result
