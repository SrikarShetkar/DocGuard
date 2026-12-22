"""Conservative label/value evidence checking; no inference or invented citations."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re, math
from .document import Line, Document
from .schema import Field

ABSENT = {"", "-", "—", "n/a", "na", "none", "null", "not available", "not disclosed", "not provided", "unknown", "pending", "redacted"}

@dataclass(frozen=True)
class Candidate:
    value: str | int | float | bool
    line: Line
    raw: str

def parse_value(raw: str, field: Field):
    raw=raw.strip()
    if raw.casefold() in ABSENT: raise ValueError("Explicitly missing or unknown value")
    if field.kind=="string":
        if field.date:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",raw): raise ValueError("Date must be ISO YYYY-MM-DD")
            return date.fromisoformat(raw).isoformat()
        return raw
    if field.kind=="boolean":
        if raw.casefold() in ("true","yes"): return True
        if raw.casefold() in ("false","no"): return False
        raise ValueError("Boolean requires yes/no or true/false")
    if not re.fullmatch(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?",raw):
        raise ValueError("Expected an unambiguous numeric literal")
    try: value=Decimal(raw.replace(",",""))
    except InvalidOperation as e: raise ValueError("Invalid number") from e
    if field.kind=="integer":
        if value != value.to_integral_value() or abs(value) > 2**53-1: raise ValueError("Not a safe integer")
        return int(value)
    result=float(value)
    if not math.isfinite(result): raise ValueError("Number out of range")
    # JSON number cannot preserve arbitrary decimal precision.
    if Decimal(str(result)) != value: raise ValueError("Number would lose precision")
    return result

def candidates(doc: Document, field: Field):
    aliases="|".join(re.escape(a) for a in sorted(field.aliases,key=len,reverse=True))
    pattern=re.compile(r"^\s*(?:"+aliases+r")\s*[:=]\s*(.*?)\s*$",re.I)
    valid=[]; invalid=[]
    for line in doc.lines:
        match=pattern.fullmatch(line.text)
        if not match: continue
        raw=match.group(1)
        try: val=parse_value(raw,field)
        except ValueError: invalid.append(line); continue
        valid.append(Candidate(val,line,raw))
    return valid,invalid

def refusal(code, reason, *, evidence=None):
    return dict(value=None,status="refused",verified=False,confidence=0.0,reason=reason,reason_code=code,source=None,evidence=evidence or [])

def decision(doc: Document, field: Field, proposal: dict | None=None, *, require_proposal=False):
    valid,invalid=candidates(doc,field)
    if doc.incomplete:
        return refusal("incomplete_document","One or more pages have no readable text; cannot rule out conflicting evidence.",evidence=[c.line.citation() for c in valid[:5]])
    if not doc.lines:
        return refusal("unreadable_document","No readable text was available.")
    if not valid:
        return refusal("invalid_or_missing_value" if invalid else "evidence_absent","Matching label has no valid value." if invalid else "No explicitly labeled supporting source line found.",evidence=[x.citation() for x in invalid[:5]])
    distinct={(type(c.value),c.value) for c in valid}
    if len(distinct)>1 or invalid:
        return refusal("ambiguous_evidence","Conflicting or invalid matching source lines; manual review required.",evidence=[c.line.citation() for c in valid[:5]]+[x.citation() for x in invalid[:5]])
    selected=valid[0]
    if require_proposal:
        if not isinstance(proposal,dict) or proposal.get("value") is None:
            return refusal("model_abstained","Model provided no acceptable candidate; evidence was not released.")
        # Exact typed value and source line must match independent parser output.
        pl=proposal.get("line"); pg=proposal.get("page")
        if type(pl) is not int or type(pg) is not int:
            return refusal("verification_failed","Model did not cite a valid page and line.")
        matching=[c for c in valid if ((type(c.value)==type(proposal.get("value"))) or (field.kind=="number" and type(proposal.get("value")) in (int,float))) and c.value==proposal["value"] and c.line.page==pg and c.line.line==pl and c.line.text==proposal.get("quote")]
        if not matching: return refusal("verification_failed","Model value or citation did not match source evidence.")
        selected=matching[0]
    source=selected.line.citation()
    return dict(value=selected.value,status="verified",verified=True,confidence=0.75 if selected.line.method=="ocr" else 1.0,reason=None,reason_code=None,source=source,evidence=[])
