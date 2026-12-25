"""
JSON Schema and finite-number validation for admission inputs.
"""

import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator


PROPOSED_ALLOCATION_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Proposed Resource Allocation",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "bandwidth_mbps",
        "compute_vcpu",
        "memory_gb",
    ],
    "properties": {
        "bandwidth_mbps": {
            "type": "number",
            "exclusiveMinimum": 0,
        },
        "compute_vcpu": {
            "type": "number",
            "exclusiveMinimum": 0,
        },
        "memory_gb": {
            "type": "number",
            "exclusiveMinimum": 0,
        },
    },
}


def _default_schema_directory():
    repository_root = Path(__file__).resolve().parents[3]
    return repository_root / "data" / "schemas"


def _load_schema(schema_path):
    with schema_path.open("r", encoding="utf-8") as schema_file:
        schema = json.load(schema_file)

    Draft202012Validator.check_schema(schema)
    return schema


def _collect_errors(instance, schema, input_name):
    validator = Draft202012Validator(schema)
    errors = []

    for error in validator.iter_errors(instance):
        path = "/" + "/".join(
            str(part) for part in error.absolute_path
        )

        if path == "/":
            path = "(root)"

        errors.append(
            "{} {}: {}".format(input_name, path, error.message)
        )

    return sorted(errors)


def _collect_non_finite_numbers(instance, input_name, path=()):
    """Reject NaN and positive or negative infinity recursively."""

    errors = []

    if isinstance(instance, float) and not math.isfinite(instance):
        location = "/" + "/".join(str(part) for part in path)

        if location == "/":
            location = "(root)"

        errors.append(
            "{} {}: non-finite numeric value is not allowed".format(
                input_name,
                location,
            )
        )

    elif isinstance(instance, dict):
        for key, value in instance.items():
            errors.extend(
                _collect_non_finite_numbers(
                    value,
                    input_name,
                    path + (key,),
                )
            )

    elif isinstance(instance, (list, tuple)):
        for index, value in enumerate(instance):
            errors.extend(
                _collect_non_finite_numbers(
                    value,
                    input_name,
                    path + (index,),
                )
            )

    return errors


def validate_verification_inputs(
    service_request,
    proposed_allocation,
    current_capacity,
    sla_policy,
    schema_dir=None,
):
    """Validate all verifier inputs. Return None if valid."""

    if schema_dir is None:
        schema_dir = _default_schema_directory()
    else:
        schema_dir = Path(schema_dir)

    schema_files = {
        "service_request": "service_request.schema.json",
        "current_capacity": "network_capacity.schema.json",
        "sla_policy": "sla_policy.schema.json",
    }

    instances = {
        "service_request": service_request,
        "current_capacity": current_capacity,
        "sla_policy": sla_policy,
        "proposed_allocation": proposed_allocation,
    }

    all_errors = []

    for input_name, filename in schema_files.items():
        schema_path = schema_dir / filename

        if not schema_path.is_file():
            raise FileNotFoundError(
                "Required JSON Schema not found: {}".format(schema_path)
            )

        schema = _load_schema(schema_path)

        all_errors.extend(
            _collect_errors(
                instances[input_name],
                schema,
                input_name,
            )
        )

    all_errors.extend(
        _collect_errors(
            proposed_allocation,
            PROPOSED_ALLOCATION_SCHEMA,
            "proposed_allocation",
        )
    )

    for input_name, instance in instances.items():
        all_errors.extend(
            _collect_non_finite_numbers(instance, input_name)
        )

    if all_errors:
        raise ValueError(
            "Verification input validation failed:\n- "
            + "\n- ".join(sorted(all_errors))
        )

    return None
