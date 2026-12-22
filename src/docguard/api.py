"""Local-only by default; never stores incoming documents or sends them externally."""
import json
import os
import shutil
from pathlib import Path
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
import fitz
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from .document import MAX_BYTES, DocumentError
from .schema import SchemaError
from .extractor import DocGuardExtractor
from .dataset import example_schema, DOMAINS

HOSTED_MAX_BYTES = 4 * 1024 * 1024
HOSTED_MAX_RESPONSE = 4_000_000

def hosted():
    return os.getenv("DOCGUARD_HOSTED") == "1" or os.getenv("VERCEL") == "1"

def upload_limit():
    return HOSTED_MAX_BYTES if hosted() else MAX_BYTES

def ocr_available():
    return not hosted() and bool(shutil.which("tesseract"))

app=FastAPI(title="DocGuard",version="0.1.0")
web=Path(__file__).parent/"web"
app.mount("/assets",StaticFiles(directory=web),name="assets")

@app.get("/",include_in_schema=False)
def index(): return FileResponse(web/"index.html")

@app.get("/api/health")
def health():
    return {"status":"ok","engine":"strict_label_baseline","version":"0.1.0","hosted":hosted(),
            "max_upload_bytes":upload_limit(),"ocr_available":ocr_available()}

@app.get("/api/sample")
def sample():
    return {"filename":"sample-invoice.txt","text":"SYNTHETIC INVOICE\nInvoice ID: INV-2027-001\nVendor: Cedar Office Supplies\nInvoice date: 2027-01-03\nTotal: 1250.50\nPaid: No\nPrior Tax ID: TAX-999\n","schema":example_schema("invoice")}

@app.get("/api/sample/pdf")
def sample_pdf():
    """An actual synthetic PDF, not an uploaded schema or disguised TXT."""
    with fitz.open() as doc:
        page=doc.new_page()
        for n,line in enumerate(sample()["text"].splitlines()):
            page.insert_text((52,65+28*n),line,fontsize=12)
        data=doc.tobytes()
    return Response(data,media_type="application/pdf",headers={"Content-Disposition":'attachment; filename="sample-invoice.pdf"'})

@app.post("/api/extract")
async def extract(document: UploadFile=File(...), schema_payload: str|None=Form(None,alias="schema"),
                  template: str|None=Form(None), field_labels: str|None=Form(None), ocr: bool=Form(False)):
    try:
        if schema_payload is not None and len(schema_payload)>150_000: raise HTTPException(413,"Schema too large")
        limit=upload_limit()
        if ocr and hosted():
            raise HTTPException(422,"OCR is not available in the hosted demo; use a text-based PDF or TXT.")
        data=await document.read(limit+1)
        if len(data)>limit: raise HTTPException(413,f"Document exceeds {limit // (1024*1024)} MiB")
        try:
            if sum(v is not None and bool(v.strip()) for v in (schema_payload,template,field_labels))>1:
                raise SchemaError("Choose automatic discovery, one template, field labels, or a custom schema.")
            spec=None
            labels=None
            if schema_payload and schema_payload.strip():
                spec=json.loads(schema_payload)
                if spec is None: raise SchemaError("A custom schema must be a JSON object.")
            elif template and template.strip():
                if template not in DOMAINS:
                    raise SchemaError("Unknown document template.")
                spec=example_schema(template)
            elif field_labels and field_labels.strip():
                if len(field_labels)>33_000: raise SchemaError("Field labels are too long.")
                labels=[x.strip() for x in field_labels.splitlines() if x.strip()]
            report=await run_in_threadpool(DocGuardExtractor(ocr=ocr).analyze,data,spec,filename=document.filename,field_labels=labels)
            response=JSONResponse(report,headers={"Cache-Control":"no-store"})
            if hosted() and len(response.body)>HOSTED_MAX_RESPONSE:
                raise HTTPException(413,"Extraction report exceeds the hosted response limit. Split the document or use the local CLI.")
            return response
        except (SchemaError,DocumentError,json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(422,str(exc)) from exc
    finally: await document.close()
