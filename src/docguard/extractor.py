from .document import read_document
from .schema import parse_schema
from .verifier import decision
from .discovery import discover_fields, fields_from_labels, describe_fields
from time import perf_counter
from typing import Protocol

class ProposalModel(Protocol):
    def propose(self, doc, fields) -> dict: ...

class DocGuardExtractor:
    """CPU rule-based engine by default; optional model proposals pass the same verifier."""
    def __init__(self, model: ProposalModel | None=None, *, ocr=False):
        self.model=model
        self.ocr=ocr
    def extract(self, document, schema=None, *, filename=None, field_labels=None):
        return self.analyze(document,schema,filename=filename,field_labels=field_labels)["fields"]
    def analyze(self, document, schema=None, *, filename=None, field_labels=None):
        start=perf_counter()
        if schema is not None and field_labels is not None:
            raise ValueError("Choose either a schema or field labels, not both.")
        doc=read_document(document,filename=filename,ocr=self.ocr)
        warnings=list(doc.warnings)
        if schema is not None:
            fields=parse_schema(schema)
            mode="schema"
        elif field_labels is not None:
            fields=fields_from_labels(field_labels)
            mode="selected_fields"
            schema=describe_fields(fields)
        else:
            fields,extra=discover_fields(doc)
            warnings.extend(extra)
            mode="automatic"
            schema=describe_fields(fields)
        proposals=self.model.propose(doc,fields) if self.model and fields else {}
        if not isinstance(proposals,dict): proposals={}
        results={f.name:decision(doc,f,proposals.get(f.name),require_proposal=self.model is not None) for f in fields}
        count=sum(r["verified"] for r in results.values())
        return {"engine":"model+strict_verifier" if self.model else "strict_label_baseline",
          "schema_mode":mode,"schema":schema,"confidence_kind":"heuristic_not_calibrated",
          "pages":doc.pages,"warnings":warnings,
          "summary":{"fields":len(fields),"verified":count,"refused":len(fields)-count,"elapsed_ms":round((perf_counter()-start)*1000,2)},
          "fields":results, "source_lines":[l.citation() for l in doc.lines]}
