"""Reproducible field-level evaluation on explicit, local gold manifests."""
import json,time
from pathlib import Path
from .extractor import DocGuardExtractor

def _ratio(n,d): return round(n/d,6) if d else None
def _same(a,b):
    if isinstance(a,bool) or isinstance(b,bool): return type(a) is type(b) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)): return a==b
    return type(a) is type(b) and a==b
def evaluate(manifest,split="test",extractor=None):
    path=Path(manifest).resolve(); root=path.parent
    engine=extractor or DocGuardExtractor()
    n=total=correct=answerable=unanswerable=claims=correct_claims=correct_refusals=unsupported_claims=hallucinations=citation_ok=citation_labeled=valid_docs=exact_docs=errors=0
    latency=[]; breakdown={}
    for line in path.read_text(encoding="utf-8").splitlines():
        row=json.loads(line)
        if split!="all" and row["split"]!=split: continue
        n+=1; start=time.perf_counter()
        file=(root/row["document"]).resolve()
        if not file.is_relative_to(root): raise ValueError("Manifest document escapes dataset directory")
        # Refuse incomplete gold rather than skew the denominator.
        gold=row["gold"]
        if set(gold)!=set(row["schema"]["properties"]): raise ValueError("Gold must cover exactly schema fields")
        try:
            result=engine.extract(file,row["schema"])
            if set(result)!=set(gold): raise ValueError("Output keys differ from gold")
            json.dumps(result,allow_nan=False); valid_docs+=1
        except Exception:
            result={}; errors+=1
        latency.append((time.perf_counter()-start)*1000); doc_exact=True
        for name,g in gold.items():
            total+=1; expected=g["value"]; r=result.get(name); actual=r.get("value") if r is not None else None
            answerable+=expected is not None; unanswerable+=expected is None
            match=r is not None and _same(actual,expected)
            correct+=match; doc_exact=doc_exact and match
            if actual is not None:
                claims+=1; correct_claims+=match; unsupported_claims+=expected is None
                if not match: hallucinations+=1
                if g.get("page") is not None and g.get("quote") is not None:
                    citation_labeled+=1; source=r.get("source") or {}
                    citation_ok+=match and source.get("page")==g["page"] and source.get("text")==g["quote"]
            if expected is None and r is not None and actual is None: correct_refusals+=1
            sc=g.get("scenario","unlabelled")
            bucket=breakdown.setdefault(sc,{"fields":0,"correct":0})
            bucket["fields"]+=1; bucket["correct"]+=int(match)
        exact_docs+=doc_exact
    if not n: raise ValueError("No documents for requested split")
    p=_ratio(correct_claims,claims); recall=_ratio(correct_claims,answerable)
    return {"split":split,"documents":n,"fields":total,"answerable":answerable,"unanswerable":unanswerable,"claims":claims,"correct_claims":correct_claims,"correct_refusals":correct_refusals,"wrong_claims":hallucinations,"errors":errors,
      "field_accuracy":_ratio(correct,total),"answer_precision":p,"answer_recall":recall,"answer_f1":round(2*p*recall/(p+recall),6) if p is not None and recall is not None and p+recall else (0 if p is not None and recall is not None else None),"refusal_accuracy":_ratio(correct_refusals,unanswerable),"wrong_claim_rate":_ratio(hallucinations,claims),"unsupported_field_claim_rate":_ratio(unsupported_claims,unanswerable),
      "citation_accuracy_on_claims_with_gold":_ratio(citation_ok,citation_labeled),"valid_output_rate":_ratio(valid_docs,n),"exact_document_rate":_ratio(exact_docs,n),"mean_latency_ms":round(sum(latency)/n,2),"scenarios":breakdown}
