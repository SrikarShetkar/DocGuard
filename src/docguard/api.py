"""Local-only by default; never stores incoming documents or sends them externally."""
import json
import os
import shutil
from pathlib import Path
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from .document import MAX_BYTES, DocumentError
from .schema import SchemaError
from .extractor import DocGuardExtractor
from .dataset import example_schema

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

@app.post("/api/extract")
async def extract(document: UploadFile=File(...), schema_payload: str=Form(...,alias="schema"), ocr: bool=Form(False)):
    try:
        if len(schema_payload)>150_000: raise HTTPException(413,"Schema too large")
        limit=upload_limit()
        if ocr and hosted():
            raise HTTPException(422,"OCR is not available in the hosted demo; use a text-based PDF or TXT.")
        data=await document.read(limit+1)
        if len(data)>limit: raise HTTPException(413,f"Document exceeds {limit // (1024*1024)} MiB")
        try:
            spec=json.loads(schema_payload)
            report=await run_in_threadpool(DocGuardExtractor(ocr=ocr).analyze,data,spec,filename=document.filename)
            response=JSONResponse(report,headers={"Cache-Control":"no-store"})
            if hosted() and len(response.body)>HOSTED_MAX_RESPONSE:
                raise HTTPException(413,"Extraction report exceeds the hosted response limit. Split the document or use the local CLI.")
            return response
        except (SchemaError,DocumentError,json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(422,str(exc)) from exc
    finally: await document.close()
