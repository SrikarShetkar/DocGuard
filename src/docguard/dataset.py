"""Deterministic fictional documents; ground truth established before rendering."""
import json, random
from pathlib import Path
import fitz

DOMAINS={
 "invoice":[("invoice_id","Invoice ID","string"),("vendor","Vendor","string"),("invoice_date","Invoice date","date"),("total","Total","number"),("paid","Paid","boolean"),("tax_id","Tax ID","string")],
 "contract":[("agreement_id","Agreement ID","string"),("customer","Customer","string"),("effective_date","Effective date","date"),("term_months","Term months","integer"),("renewable","Renewable","boolean"),("signatory","Signatory","string")],
 "report":[("report_id","Report ID","string"),("organization","Organization","string"),("report_date","Report date","date"),("sample_size","Sample size","integer"),("peer_reviewed","Peer reviewed","boolean"),("funding_source","Funding source","string")]
}

def example_schema(domain):
    return {"type":"object","properties":{key:{"type":"string" if kind=="date" else kind,"title":label,**({"format":"date"} if kind=="date" else {})} for key,label,kind in DOMAINS[domain]}}

def _value(rng,kind,i,j):
    if kind=="date": return f"2025-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}"
    if kind=="number": return rng.randint(100,999999)/100
    if kind=="integer": return rng.randint(1,100)
    if kind=="boolean": return bool(rng.randrange(2))
    return f"Fictional {rng.choice(['Orion','Cedar','Nimbus','Maple','Aster'])} {i:06d}-{j}"

def _literal(v): return ("Yes" if v else "No") if isinstance(v,bool) else str(v)

def generate_dataset(destination, count=100, seed=42):
    if not 1<=count<=50000: raise ValueError("count must be 1–50,000")
    root=Path(destination); root.mkdir(parents=True,exist_ok=True)
    if (root/"manifest.jsonl").exists() or (root/"documents").exists(): raise ValueError("Use a new output directory")
    (root/"documents").mkdir()
    rng=random.Random(seed)
    with (root/"manifest.jsonl").open("w",encoding="utf-8") as manifest, (root/"sft.jsonl").open("w",encoding="utf-8") as sft, (root/"preferences.jsonl").open("w",encoding="utf-8") as prefs:
        from .document import read_document
        from .schema import parse_schema
        from .prompt import make_prompt, SYSTEM
        for i in range(count):
            domain=list(DOMAINS)[i%len(DOMAINS)]; schema=example_schema(domain)
            # Stable disjoint document-level split. Templates are shared; document IDs are not.
            split="test" if i%10==0 else "validation" if i%10==1 else "train"
            pages=[[f"SYNTHETIC {domain.upper()} | No real personal information"],["Supplementary notes | Synthetic example"]]
            gold={}; expected={}; failures=[]
            for j,(key,label,kind) in enumerate(DOMAINS[domain]):
                val=_value(rng,kind,i,j); page=(i+j)%2
                scenario=rng.choices(["present","missing","explicit_null","conflict","distractor","invalid"],[53,15,8,9,10,5])[0]
                if scenario=="invalid" and kind=="string": scenario="explicit_null"
                if scenario=="present":
                    line=f"{label}: {_literal(val)}"; pages[page].append(line)
                    gold[key]={"value":val,"page":page+1,"quote":line,"scenario":scenario}
                else:
                    gold[key]={"value":None,"page":None,"quote":None,"scenario":scenario}
                    failures.append((key,val))
                    if scenario=="explicit_null": pages[page].append(f"{label}: Not provided")
                    if scenario=="conflict":
                        alt = not val if isinstance(val,bool) else val+1 if isinstance(val,(int,float)) else ("2025-01-01" if val!="2025-01-01" else "2025-01-02") if kind=="date" else val+" Revised"
                        pages[page].append(f"{label}: {_literal(val)}"); pages[1-page].append(f"{label}: {_literal(alt)}")
                    if scenario=="distractor": pages[page].append(f"Previous {label}: {_literal(val)}")
                    if scenario=="invalid": pages[page].append(f"{label}: approx. {_literal(val)}")
            file=f"documents/{i:06d}-{domain}.pdf"
            with fitz.open() as pdf:
                for content in pages:
                    page=pdf.new_page()
                    for k,line in enumerate(content): page.insert_text((50,65+k*23),line,fontsize=11)
                pdf.save(root/file)
            doc=read_document(root/file)
            for key,g in gold.items():
                if g["value"] is None: expected[key]=None; continue
                lines=[l for l in doc.lines if l.page==g["page"] and l.text==g["quote"]]
                if len(lines)!=1: raise RuntimeError("Synthetic evidence render mismatch")
                expected[key]=dict(value=g["value"],page=g["page"],line=lines[0].line,quote=g["quote"])
            row={"id":f"{seed}-{i:06d}","document":file,"domain":domain,"split":split,"schema":schema,"gold":gold}
            manifest.write(json.dumps(row)+"\n")
            messages=[{"role":"system","content":SYSTEM},{"role":"user","content":make_prompt(doc.lines,parse_schema(schema))},{"role":"assistant","content":json.dumps(expected)}]
            sft.write(json.dumps({"id":row["id"],"split":split,"messages":messages})+"\n")
            if failures:
                key,fabricated=failures[0]
                rejected={**expected,key:{"value":fabricated,"page":1,"line":1,"quote":doc.lines[0].text}}
                prefs.write(json.dumps({"id":row["id"],"split":split,"prompt":messages[:2],"chosen":json.dumps(expected),"rejected":json.dumps(rejected)})+"\n")
    return {"documents":count,"seed":seed,"manifest":str(root/"manifest.jsonl"),"note":"Synthetic data only; shared templates are not an independent real-world benchmark."}
