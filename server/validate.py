"""Check tool arguments against their JSON schema (the small subset this server uses)."""

import math

_TYPES = {"string": str, "object": dict, "array": list, "boolean": bool}


def _is(kind, v):
    if kind in ("integer", "number"):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return False
        return isinstance(v, int) if kind == "integer" else abs(v) < 1e150 and math.isfinite(v)
    return isinstance(v, _TYPES[kind])


def check(schema, value, name="arguments"):
    """Raise ValueError with a fixable message when value does not fit schema."""
    kinds = schema.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if not any(_is(k, value) for k in kinds):
        raise ValueError(f"{name} must be a valid {' or '.join(kinds)}.")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{name} must be one of: {', '.join(schema['enum'])}.")
    if isinstance(value, (str, list)):
        limit = schema.get("maxLength") or schema.get("maxItems")
        if limit and len(value) > limit:
            raise ValueError(f"{name} is too long: the limit is {limit:,}.")
    if "minimum" in schema and value < schema["minimum"]:
        raise ValueError(f"{name} must be at least {schema['minimum']}.")
    if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
        raise ValueError(f"{name} must be above {schema['exclusiveMinimum']}.")
    if "maximum" in schema and value > schema["maximum"]:
        raise ValueError(f"{name} must be at most {schema['maximum']}.")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            check(schema["items"], item, f"{name}[{i}]")
    if isinstance(value, dict) and "properties" in schema:
        unknown = sorted(set(value) - set(schema["properties"]))
        missing = sorted(set(schema["required"]) - set(value))
        if unknown:
            raise ValueError(f"Unknown argument: {', '.join(unknown)}.")
        if missing:
            raise ValueError(f"Missing argument: {', '.join(missing)}.")
        for key, item in value.items():
            check(schema["properties"][key], item, key)
