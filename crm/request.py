import json

from rules import Refused


def read_json(raw: str) -> dict:
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as e:
        raise Refused(f"The request is not valid JSON: {e.msg}, line {e.lineno}.") from None
    if not isinstance(body, dict):
        raise Refused("The request must be one JSON object.")
    return body


def check_keys(body: dict, allowed: set[str], required: set[str]) -> None:
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise Refused(f"Unknown field(s): {', '.join(unknown)}.")
    missing = sorted(k for k in required if k not in body)
    if missing:
        raise Refused(f"Missing field(s): {', '.join(missing)}.")


def text_field(body: dict, key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip():
        raise Refused(f'"{key}" must be text.')
    return value


def list_field(body: dict, key: str) -> tuple[str, ...]:
    value = body.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise Refused(f'"{key}" must be a list of text.')
    return tuple(value)


def bool_field(body: dict, key: str) -> bool | None:
    value = body.get(key)
    if value is not None and not isinstance(value, bool):
        raise Refused(f'"{key}" must be true, false or left out.')
    return value


def map_field(body: dict, key: str) -> dict[str, str]:
    value = body.get(key, {})
    if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise Refused(f'"{key}" must map names to text, for example {{"Office": "Main office"}}.')
    return value
