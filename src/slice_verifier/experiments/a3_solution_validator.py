"""Independent validation of A3 MILP-selected allocations."""

import math


RESOURCE_KEYS = (
    "bandwidth_mbps",
    "compute_vcpu",
    "memory_gb",
)


def _number(value, label):
    if isinstance(value, bool):
        raise ValueError("{} must be numeric.".format(label))

    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError("{} must be numeric.".format(label))

    if not math.isfinite(result) or result < 0:
        raise ValueError("{} must be finite and nonnegative.".format(label))

    return result


def _interval(item, label):
    start = _number(item.get("start_time_s"), label + ".start_time_s")
    end = _number(item.get("end_time_s"), label + ".end_time_s")

    if end <= start:
        raise ValueError("{} has an invalid service interval.".format(label))

    return start, end


def _allocation(item, label):
    allocation = item.get("allocation")

    if not isinstance(allocation, dict):
        raise ValueError("{} allocation must be a dictionary.".format(label))

    return {
        key: _number(allocation.get(key), label + "." + key)
        for key in RESOURCE_KEYS
    }


def validate_a3_solution(
    candidates,
    capacity,
    selected_request_ids,
    existing_reservations=None,
):
    """Validate the complete selected solution before any reservation.

    Returns:
        {
            "valid": bool,
            "errors": list,
            "selected_request_ids": list,
        }

    Existing reservations are included in interval-based capacity checks.
    """

    errors = []
    existing_reservations = existing_reservations or []

    if not isinstance(candidates, list):
        return {
            "valid": False,
            "errors": ["candidates must be a list."],
            "selected_request_ids": [],
        }

    if not isinstance(capacity, dict):
        return {
            "valid": False,
            "errors": ["capacity must be a dictionary."],
            "selected_request_ids": [],
        }

    if not isinstance(selected_request_ids, (list, tuple, set)):
        return {
            "valid": False,
            "errors": ["selected_request_ids must be a collection."],
            "selected_request_ids": [],
        }

    try:
        limits = {
            key: _number(capacity.get(key), "capacity." + key)
            for key in RESOURCE_KEYS
        }
    except ValueError as exc:
        return {
            "valid": False,
            "errors": [str(exc)],
            "selected_request_ids": [],
        }

    candidate_by_id = {}

    for candidate in candidates:
        if not isinstance(candidate, dict):
            errors.append("Candidate must be a dictionary.")
            continue

        request_id = candidate.get("request_id")

        if not isinstance(request_id, str) or not request_id:
            errors.append("Candidate has an invalid request_id.")
            continue

        if request_id in candidate_by_id:
            errors.append("Duplicate candidate ID: {}".format(request_id))
            continue

        candidate_by_id[request_id] = candidate

    selected_ids = list(selected_request_ids)

    if len(selected_ids) != len(set(selected_ids)):
        errors.append("Selected request IDs contain duplicates.")

    selected = []

    for request_id in selected_ids:
        candidate = candidate_by_id.get(request_id)

        if candidate is None:
            errors.append("Unknown selected request ID: {}".format(request_id))
            continue

        if candidate.get("eligible") is not True:
            errors.append("Ineligible selected request: {}".format(request_id))
            continue

        try:
            allocation = _allocation(candidate, request_id)
            start, end = _interval(candidate, request_id)
            selected.append({
                "request_id": request_id,
                "allocation": allocation,
                "start": start,
                "end": end,
            })
        except ValueError as exc:
            errors.append(str(exc))

    reservations = []

    for index, reservation in enumerate(existing_reservations):
        if not isinstance(reservation, dict):
            errors.append("Existing reservation {} is invalid.".format(index))
            continue

        try:
            allocation = _allocation(reservation, "reservation {}".format(index))
            start, end = _interval(
                reservation, "reservation {}".format(index)
            )
            reservations.append({
                "request_id": "existing-{}".format(index),
                "allocation": allocation,
                "start": start,
                "end": end,
            })
        except ValueError as exc:
            errors.append(str(exc))

    all_items = reservations + selected

    # Check capacity at every interval segment. Half-open intervals mean
    # a reservation ending at t does not overlap one starting at t.
    event_times = sorted({
        time
        for item in all_items
        for time in (item["start"], item["end"])
    })

    for start, end in zip(event_times, event_times[1:]):
        if end <= start:
            continue

        active = [
            item for item in all_items
            if item["start"] < end and item["end"] > start
        ]

        for resource in RESOURCE_KEYS:
            used = sum(
                item["allocation"][resource] for item in active
            )

            if used > limits[resource] + 1e-9:
                errors.append(
                    "Capacity exceeded for {} during [{}, {}): "
                    "{} > {}".format(
                        resource, start, end, used, limits[resource]
                    )
                )

    return {
        "valid": not errors,
        "errors": errors,
        "selected_request_ids": selected_ids,
    }
