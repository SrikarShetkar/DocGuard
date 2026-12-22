# Limitations and threat model

- Supports flat scalar object schemas only, not nested arrays, tables, field relationships, multi-line logical values, rich constraints or arbitrary JSON Schema. Unknown schema keywords are rejected.
- Only recognizes explicit single-line `label: value` or `label = value` with exact labels/aliases. This is intentionally conservative; unrecognized semantic evidence may lead to false refusals. Matching literal labels may still occur in untrusted or misleading document sections.
- Does not resolve time scopes, units, conditional terms, real-world truth or contradictions in unlabeled prose. Money symbols/units and ambiguous date formats are refused rather than guessed. OCR output can be wrong, including an exact match to an incorrectly recognized label. Review original documents for consequential use.
- OCR is opt-in, English, image-only pages; partially scanned pages with any extracted text may be missed. If any page has no readable text, the strict verifier refuses all fields to avoid ignoring possible conflict.
- PDF/TXT 20 MiB, 150 pages (PDF), extracted text 1.5M characters, bounded schemas. PDF parsing and OCR run locally; OCR has a per-page timeout and pixel limit. These controls are not a hardened sandbox.
- Qwen model backend is optional and uses a parser-derived text representation. Its proposal must pass deterministic verification, so it cannot recover evidence beyond the baseline's label matcher. This is a starting ablation, not the final research design.
- Confidence is illustrative heuristic (PDF/text matching 1, OCR 0.75, refused 0), not statistically calibrated.
- Synthetic examples intentionally use label patterns the parser knows. Scores on them test mechanics, not model generalization.
- Source text is exposed in the report so users can inspect evidence; do not share reports containing confidential data. No database, user auth, multi-tenant isolation or production hosting.
- Do not treat generated JSON as authoritative for financial, medical or legal decisions.
