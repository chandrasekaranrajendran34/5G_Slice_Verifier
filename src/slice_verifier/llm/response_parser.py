"""Parse and validate structured JSON responses from LLM providers."""

import json


def parse_json_response(content):
    if not isinstance(content, str) or not content.strip():
        raise ValueError("LLM response content is empty")

    try:
        result = json.loads(content)
    except (ValueError, TypeError) as exc:
        raise ValueError("LLM response is not valid JSON") from exc

    if not isinstance(result, dict):
        raise ValueError("LLM response must be a JSON object")

    return result


def require_fields(data, fields):
    if not isinstance(data, dict):
        raise ValueError("Response must be a dictionary")

    missing = [field for field in fields if field not in data]
    if missing:
        raise ValueError("Missing required response fields: {}".format(missing))

    return data
