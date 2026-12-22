# Research protocol

**Question:** Can refusal learning plus grounded verification reduce unsupported claims while preserving extraction recall?

## Experimental design
- Compare strict rules, base model with prompt, base model with verifier, SFT with verifier, and future DPO/RAFT variants. The current evaluator covers strict baseline and model+verifier; raw-model ablation requires separate implementation.
- Freeze test data before training. Begin with distinct synthetic documents, then use external real documents with verified license/provenance and independent gold. Shared synthetic templates have substantial leakage risk; use newly developed layouts and domains for external validation.
- Report precision, recall, F1, field accuracy, correct refusals among unanswerable fields, incorrect claims among claims, unsupported-field claims among absent fields, citation accuracy on gold-cited claims, validity, exact-document success, latency, GPU memory and throughput where measured. Zero denominators are null.
- Include uncertainty intervals (bootstrap at document level), scenario/domain breakdown, error cases and coverage vs precision. Always distinguish refusal from an execution error.
- Check source existence and semantic relevance separately; label aliases and exact matched spans do not prove correctness for all document structures.
- Do not report baseline benchmark results as fine-tuning performance.

## External benchmark
ExtractBench was proposed as the primary benchmark in the project roadmap. Its published version and dataset license/access must be checked before ingestion. No ExtractBench PDFs or results are included. Convert supported scalar fields into this explicit JSONL manifest (one row per document):

```json
{"id":"external-1","document":"documents/report.pdf","split":"test","schema":{"type":"object","properties":{"vendor":{"type":"string"}}},"gold":{"vendor":{"value":"Example","page":1,"quote":"Vendor: Example","scenario":"present"}}}
```

Document paths are relative to the manifest directory. Gold keys must match schema properties. Use null value if explicitly unanswerable, and page/quote null if citation gold is not supplied. Never build gold using DocGuard outputs. The evaluator excludes claims without citation gold from citation denominator. Official ExtractBench hierarchical and array schemas and official scoring may differ; use official evaluation tooling for headline benchmark comparisons and report any subset clearly.

## Starter empirical result
The bundled synthetic test split (seed 42, 10 docs, 60 fields) contains 31 answerable and 29 unanswerable fields. The baseline returned 31 correct claims and 29 correct refusals; no wrong claims or execution errors. All 31 accepted gold citations matched. This reflects a constrained generator designed for explicit source labels and **does not establish real-world accuracy**. See examples/baseline-test-report.json for executable results. Runtime is machine-specific.
