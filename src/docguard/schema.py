"""A strict, bounded scalar schema subset. Never silently accept incompatible schemas."""
from dataclasses import dataclass
import re
from typing import Any

class SchemaError(ValueError):
    pass

@dataclass(frozen=True)
class Field:
    name: str
    kind: str
    aliases: tuple[str, ...]
    date: bool = False

def parse_schema(schema: Any) -> list[Field]:
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise SchemaError("Schema must be a JSON object with type: object and properties.")
    if set(schema) - {"type", "properties", "title", "description", "required", "additionalProperties", "$schema"}:
        raise SchemaError("Unsupported top-level schema keyword.")
    props = schema.get("properties")
    if not isinstance(props, dict) or not 1 <= len(props) <= 400:
        raise SchemaError("Provide between 1 and 400 properties.")
    if "required" in schema and (not isinstance(schema["required"], list) or any(not isinstance(x, str) or x not in props for x in schema["required"])):
        raise SchemaError("required must list known property names.")
    fields = []
    for name, spec in props.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,79}", name):
            raise SchemaError("Property names must be 1–80 characters: letters, digits, _, . or -.")
        if not isinstance(spec, dict) or set(spec) - {"type", "title", "description", "aliases", "format"}:
            raise SchemaError(f"{name}: unsupported schema keyword (scalar fields only).")
        kind = spec.get("type")
        if kind not in ("string", "number", "integer", "boolean"):
            raise SchemaError(f"{name}: only string, number, integer or boolean supported.")
        if "format" in spec and (kind != "string" or spec["format"] != "date"):
            raise SchemaError(f"{name}: only string format date is supported.")
        aliases = spec.get("aliases", [])
        if not isinstance(aliases, list) or len(aliases) > 20 or any(not isinstance(a, str) or not a.strip() or len(a)>100 or "\n" in a or ":" in a for a in aliases):
            raise SchemaError(f"{name}: aliases must be 0–20 short labels with no colon/newline.")
        title = spec.get("title")
        if title is not None and (not isinstance(title, str) or not title.strip() or len(title)>100 or "\n" in title or ":" in title):
            raise SchemaError(f"{name}: invalid title.")
        default = re.sub(r"[_\-.]+", " ", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name))
        fields.append(Field(name, kind, tuple(dict.fromkeys([default, name, *([title] if title else []), *aliases])), spec.get("format") == "date"))
    return fields
