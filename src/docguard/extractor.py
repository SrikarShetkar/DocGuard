from .document import read_document
from .schema import parse_schema
from .verifier import decision
from time import perf_counter
from typing import Protocol

class ProposalModel(Protocol):
    def propose(self, doc, fields) -> dict: ...

class DocGuardExtractor:
    """CPU rule-based engine by default; optional model proposals pass the same verifier."""
    def __init__(self, model: ProposalModel | None=None, *, ocr=False):
        self.model=model
        self.ocr=ocr
    def extract(self, document, schema, *, filename=None):
        return self.analyze(document,schema,filename=filename)["fields"]
    def analyze(self, document, schema, *, filename=None):
        start=perf_counter()
        fields=parse_schema(schema)
        doc=read_document(document,filename=filename,ocr=self.ocr)
        proposals=self.model.propose(doc,fields) if self.model else {}
        if not isinstance(proposals,dict): proposals={}
        results={f.name:decision(doc,f,proposals.get(f.name),require_proposal=self.model is not None) for f in fields}
        count=sum(r["verified"] for r in results.values())
        return {"engine":"model+strict_verifier" if self.model else "strict_label_baseline",
          "confidence_kind":"heuristic_not_calibrated","pages":doc.pages,"warnings":doc.warnings,
          "summary":{"fields":len(fields),"verified":count,"refused":len(fields)-count,"elapsed_ms":round((perf_counter()-start)*1000,2)},
          "fields":results, "source_lines":[l.citation() for l in doc.lines]}
