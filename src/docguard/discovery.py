"""Conservative document-only field discovery, separate from target-schema evaluation."""
from collections import OrderedDict
import re
from .document import Document
from .schema import Field, SchemaError

# Keep discovery limited to explicitly delimited labels: no sentence completion
# or semantic inference. Labels may contain spaces, digits and common punctuation.
LABEL = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 _./&()#%+-]{0,79}?)\s*[:=]\s*(.*?)\s*$")
MAX_DISCOVERED_FIELDS = 100


def _key(label: str, used: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_")[:70] or "field"
    if not base[0].isalpha():
        base = "field_" + base
    name = base
    number = 2
    while name in used:
        name = f"{base}_{number}"
        number += 1
    used.add(name)
    return name


def fields_from_labels(labels: list[str]) -> list[Field]:
    """Exact labels are preserved. Values stay strings (e.g. IDs with leading zeros)."""
    if not labels or len(labels) > 400:
        raise SchemaError("Enter between 1 and 400 field labels, one per line.")
    result = []
    used = set()
    seen = set()
    for label in labels:
        label = label.strip()
        if not label or len(label) > 80 or not LABEL.fullmatch(label + ":"):
            raise SchemaError("Use short English field labels (e.g. Invoice ID), without colons.")
        if label.casefold() in seen:
            continue
        seen.add(label.casefold())
        result.append(Field(_key(label, used), "string", (label,)))
    return result


def discover_fields(doc: Document) -> tuple[list[Field], list[str]]:
    """Discover unique literal labels; don't confuse unknown targets with missing evidence."""
    labels = OrderedDict()
    for line in doc.lines:
        match = LABEL.fullmatch(line.text)
        if match:
            label = match.group(1).strip()
            labels.setdefault(label.casefold(), label)
    warnings = []
    if len(labels) > MAX_DISCOVERED_FIELDS:
        warnings.append(f"Automatic discovery is limited to the first {MAX_DISCOVERED_FIELDS} distinct labels.")
    selected = list(labels.values())[:MAX_DISCOVERED_FIELDS]
    if not selected:
        warnings.append("No explicit label/value fields detected. Read the source text below or select expected fields to check for evidence.")
        return [], warnings
    return fields_from_labels(selected), warnings


def describe_fields(fields: list[Field]) -> dict:
    return {"type":"object","properties":{
        f.name: {"type":f.kind,"title":f.aliases[0],**({"format":"date"} if f.date else {})}
        for f in fields
    }}
