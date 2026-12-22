# Hosted research demo

Vercel serves the existing FastAPI app through `app.py`; the browser interface and JSON API are deployed as one project. No external model service or environment secrets are needed for the CPU label baseline. The optional GPU-model extras are not part of the hosted runtime.

- Input: text-based PDF or UTF-8 TXT, maximum 4 MiB per upload; response maximum 4 MB.
- Tesseract OCR is intentionally unavailable in the Vercel demo. Run locally for scanned documents.
- The same deterministic verifier and refusal behavior is used; this is not a trained 7B model.
- Only upload non-sensitive or synthetic examples. This public research demo lacks production authentication, persistent rate-limiting, and independent external security review.
- Local CLI and FastAPI keep their 20 MiB upload limit and optional OCR when Tesseract is installed.

To run the hosted profile locally: `python -m uvicorn app:app`. To run the original local profile: `docguard serve`.

## PDF-first extraction

Upload a text-based PDF or TXT directly with no schema. Automatic mode discovers explicit label/value lines (values remain strings to preserve IDs). It cannot infer which missing fields you want. Select Invoice, Contract or Research Report for predefined typed fields, or enter individual field names to test refusal. Custom JSON is optional. Documents with no explicit labels still show extracted source text rather than invented fields. Use local OCR for image-only documents.
