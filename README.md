# DocGuard

**Teaching 7B Models to Refuse Extraction When Evidence Is Absent**

An evidence-first document extraction research prototype. DocGuard converts PDF or UTF-8 text into schema-driven JSON. It returns an explicit null with a reason if the document offers no acceptable evidence. Every accepted result links to the exact observed line, page and (for PDFs) bounding box.

**Release 0.1.0 — tested CPU baseline.** This is not a fine-tuned 7B model, a production compliance system, or a claim of hallucination-free AI.

## Quick start (Windows, macOS, Linux)

Install Python 3.10–3.12. Open a terminal in this folder.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[test]"
docguard serve
```

Open **http://127.0.0.1:8000** and click **Load sample invoice**, then **Run extraction**. Upload your own PDF/TXT and edit its JSON schema. Select a field to inspect evidence, or download the complete report. API docs: http://127.0.0.1:8000/docs.

The UI requires no Node/npm build and no API key. For optional English OCR on image-only pages, install Tesseract 5 separately and put it on your PATH. It is not bundled.

## What is implemented?

- Local, schema-driven PDF/TXT extraction with page/line citations and PDF coordinate boxes.
- Strict typed values, aliases and ISO date validation; up to 400 scalar fields.
- Explicit refusals for absent, incompatible, ambiguous or unreadable evidence.
- Model proposals accepted only if value AND citation match independently parsed evidence.
- Responsive browser extraction workspace, evidence inspector, JSON export, FastAPI route and OpenAPI, CLI, Python SDK.
- 100 deterministic synthetic PDFs (three document domains), ground truth, train/validation/test split, SFT chat samples and preference pairs.
- Reproducible evaluation: accuracy, false claims, refusal accuracy, precision/recall, citations, valid outputs, document exactness and elapsed time.
- Optional CUDA Qwen2.5-VL proposal backend and experimental single-GPU text-grounded QLoRA SFT script. Neither was run here.
- 28 automated tests, including actual OCR on a scanned test page, if Tesseract is installed.

## Extraction contract

```json
{
  "type": "object",
  "properties": {
    "vendor": {"type": "string", "aliases": ["Supplier"]},
    "total": {"type": "number", "title": "Invoice total"},
    "paid": {"type": "boolean"},
    "invoice_date": {"type": "string", "format": "date"}
  }
}
```

For example, a document line `Supplier: Cedar Supplies` supports `vendor`. A line `Previous Supplier: Other Inc.` does not. A second conflicting matching line causes refusal. The baseline does not infer values from prose or calculate missing amounts. All fields appear in the response, regardless of whether they are required.

```json
{
  "value": null,
  "status": "refused",
  "verified": false,
  "confidence": 0.0,
  "reason": "No explicitly labeled supporting source line found.",
  "reason_code": "evidence_absent",
  "source": null,
  "evidence": []
}
```

An accepted field contains `source: {page,line,text,bbox,method}`; `bbox` is a line rectangle in unrotated PDF points (not pixel coordinates) and is null for TXT. Confidence is **heuristic**, not a model probability.

## Command line

```bash
docguard extract --document examples/sample-invoice.pdf --schema examples/invoice-schema.json --output result.json
docguard batch --input-dir examples/synthetic100/documents --schema examples/invoice-schema.json --output-dir outputs/batch
docguard generate --count 1000 --seed 73 --output-dir datasets/generated
docguard evaluate --manifest examples/synthetic100/manifest.jsonl --split test
python -m unittest discover -s tests -v
```

Batch mode applies the same schema to every PDF/TXT. For a mixed-domain dataset, the manifest evaluator uses each document's own schema.

## Python SDK

```python
from docguard import DocGuardExtractor

schema = {"type": "object", "properties": {"vendor": {"type": "string"}}}
extractor = DocGuardExtractor(ocr=False)
fields = extractor.extract("examples/sample-invoice.pdf", schema)
print(fields["vendor"])
report = extractor.analyze("examples/sample-invoice.pdf", schema)
```

## API

```bash
curl -F "document=@examples/sample-invoice.pdf" -F "schema=<examples/invoice-schema.json" -F "ocr=false" http://127.0.0.1:8000/api/extract
```

Uploads are processed in memory, except framework-managed transient multipart files, and closed after the request. No user account, external AI service, persistent storage, or document logging is deliberately implemented. Bind to localhost by default; **do not expose publicly** without auth, rate limits, sandboxed PDF/OCR workers, malware controls, and deployment review.

## Architecture

```text
PDF / TXT ──► parser / optional OCR ──► indexed source lines
                                         │
JSON schema ──► validate types & aliases ─┼──► strict evidence matching
                                         │           │
Optional local Qwen model ──► proposals ─────────► verifier
                                                     │
                                             verified / refused
                                                     │
                                        JSON + citations + warnings
                                         CLI / SDK / FastAPI / UI
```

## Research status and roadmap

| Stage | Status |
|---|---|
| Foundation, extraction & refusal engine | Implemented and tested |
| Synthetic data & evaluation | Implemented; 100 starter docs bundled |
| Qwen2.5-VL base inference | Optional adapter code; requires validation on GPU |
| QLoRA SFT | Experimental starter script; not trained |
| DPO, RAFT-style learning | Preference/distractor data provided, training remains |
| ExtractBench | Manifest evaluator ready for converted scalar data; official ingestion/evaluation remains |
| Calibrated confidence, semantic/table/nested extraction | Future work |
| Research paper & Hugging Face checkpoints | Future work |

See [Research plan](docs/RESEARCH.md), [Training](docs/TRAINING.md) and [Limitations](docs/LIMITATIONS.md). The included synthetic benchmark is narrow and intentionally aligned with the parser. It is **not** evidence of generalization or superiority to other models. No real benchmark score or pretrained/fine-tuned model is claimed.

License: Apache-2.0 for original project code. The included synthetic PDFs are fictional and generated by this project. Model and external datasets have their own terms. PyMuPDF is separately licensed; review dependency licensing before redistributing or offering a hosted service.

### PDF-first web interface

Just upload a PDF or TXT and run automatic extraction; no JSON schema file is needed. Automatic mode discovers explicit label/value pairs and keeps their text; unlabeled documents still expose readable source lines. Use a predefined template or type exact expected field names to test missing-field refusal. An advanced JSON schema remains optional. The hosted demo accepts text-based PDFs up to 4 MiB, not scanned PDFs requiring OCR.
