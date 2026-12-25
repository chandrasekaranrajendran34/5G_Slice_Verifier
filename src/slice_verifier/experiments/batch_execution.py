import math


VALID_DECISIONS = {
    "admit",
    "reject",
    "counter_offer",
    "not_evaluated",
}


def validate_batch_records(records, workload_items, arm_id, seed):
    """
    Validate a complete batch result against its input workload.

    Returns the original records after successful validation.
    Does not modify records or workload items.
    """

    if not isinstance(records, list):
        raise ValueError("Batch output must be a list")

    if not isinstance(workload_items, list):
        raise ValueError("Workload items must be a list")

    if not workload_items:
        raise ValueError("Workload must not be empty")

    expected_ids = []

    for item in workload_items:
        if not isinstance(item, dict):
            raise ValueError("Every workload item must be a dictionary")

        request = item.get("request")
        if not isinstance(request, dict):
            raise ValueError("Workload item has no valid request")

        request_id = request.get("request_id")
        if not isinstance(request_id, str) or not request_id:
            raise ValueError("Workload item has an invalid request_id")

        if item.get("seed") != seed:
            raise ValueError("Workload seed mismatch")

        expected_ids.append(request_id)

    if len(expected_ids) != len(set(expected_ids)):
        raise ValueError("Duplicate request IDs in input workload")

    if len(records) != len(expected_ids):
        raise ValueError(
            "Batch output count does not match workload count"
        )

    returned_ids = []

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Every batch record must be a dictionary")

        request_id = record.get("request_id")
        if not isinstance(request_id, str) or not request_id:
            raise ValueError("Batch record has an invalid request_id")

        returned_ids.append(request_id)

        if record.get("seed") != seed:
            raise ValueError(
                "Batch record seed mismatch for " + request_id
            )

        if record.get("arm_id") != arm_id:
            raise ValueError(
                "Batch record arm_id mismatch for " + request_id
            )

        decision = record.get("decision")
        if decision not in VALID_DECISIONS:
            raise ValueError(
                "Invalid decision for " + request_id
            )

        if decision == "not_evaluated":
            solver_status = record.get("solver_status")
            if arm_id != "A3" or not isinstance(
                solver_status, str
            ) or not solver_status.strip():
                raise ValueError(
                    "not_evaluated requires A3 and solver_status"
                )

        latency = record.get("decision_latency_ms")
        if latency is not None:
            if isinstance(latency, bool) or not isinstance(
                latency, (int, float)
            ):
                raise ValueError(
                    "Invalid decision latency for " + request_id
                )

            if not math.isfinite(latency) or latency < 0:
                raise ValueError(
                    "Invalid decision latency for " + request_id
                )

    if len(returned_ids) != len(set(returned_ids)):
        raise ValueError("Duplicate request IDs in batch output")

    if set(returned_ids) != set(expected_ids):
        missing = set(expected_ids) - set(returned_ids)
        unknown = set(returned_ids) - set(expected_ids)

        raise ValueError(
            "Batch request ID mismatch: "
            f"missing={sorted(missing)}, unknown={sorted(unknown)}"
        )

    return records
