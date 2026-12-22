# Optional Qwen2.5-VL research workflow

Use the CPU baseline first. Training is experimental and GPU-dependent; the supplied environment had no PyTorch/Transformers/CUDA. A GPU with sufficient VRAM is required. Starting with Qwen2.5-VL-3B is a reasonable smoke test before the intended 7B study. Do not infer hardware cost/time from estimates.

1. Install compatible CUDA PyTorch following its official instructions, then `python -m pip install -e ".[model]"`. Check `torch.cuda.is_available()`.
2. Generate unique seed datasets. Keep held-out test documents and real benchmark data strictly separate from training and hyperparameter selection.
3. Run a small base-model evaluation:

```bash
docguard evaluate --manifest examples/synthetic100/manifest.jsonl --split test --model Qwen/Qwen2.5-VL-3B-Instruct --four-bit
```

4. Experimental supervised fine-tuning (from the repository root):

```bash
python scripts/train_sft.py --data examples/synthetic100/sft.jsonl --model Qwen/Qwen2.5-VL-3B-Instruct --epochs 1 --four-bit --output checkpoints/smoke
```

5. Compare adapted inference and the original checkpoint:

```bash
docguard evaluate --manifest examples/synthetic100/manifest.jsonl --split test --model Qwen/Qwen2.5-VL-3B-Instruct --adapter checkpoints/smoke --four-bit --output adapted.json
```

The training script masks system/user tokens and padding, ignores overlength examples with a count, uses document-level train and validation partitions, and saves a PEFT adapter. It uses the **text decoder of the vision-language checkpoint**, not page-image fine-tuning. Model inputs include the parser's line IDs to support exact citation checking. Inference chunks field requests into groups of eight; if document tokens exceed the context budget it fails closed rather than silently dropping source text.

No GPU-run validation is included. Resolve library/GPU compatibility and inspect token masking on a tiny batch before starting a costly run. If a newer Transformers version changes the chat template, the script checks the prefix alignment and stops instead of training on incorrect targets.

## Future experiments

- DPO: `preferences.jsonl` contains chosen evidence-grounded answers and rejected fabricated claims, keyed by document split. Only training rows should be used to train; verify pairs, expand negative diversity and compare against SFT.
- RAFT-style distractors: synthetic records include distractor/near-label cases, but do not yet train retrieval over oracle and distractor chunks. Implement a page/chunk retriever and measure recall and refusal under distractors.
- Add actual page-image samples and a vision collator for end-to-end VLM fine-tuning, evaluate scanned text accuracy and citation geometry.
- Calibrate confidence on separate labeled real validation data. Raw model confidence is not a calibrated probability.
