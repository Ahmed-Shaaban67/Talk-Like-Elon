# Evaluation — Member 4

## Status

Automatic evaluation is complete: 207 held-out questions, three model variants, 621 outputs. Human review, confirmation of M5 export lineage, and team acceptance are pending. See `final_analysis_report.md` and `rubric.md`. The root notebook and team report are coordinated with their owners.

| Metric | Base (GPU) | Fine-tuned (GPU) | GGUF (CPU) |
|---|---:|---:|---:|
| Mean ROUGE-L F1 | 0.1060 | 0.1242 | 0.1073 |
| Mean latency (s) | 3.388 | 7.138 | 6.278 |
| Token-limit hits | 4 | 44 | 104 |
| High repetition flags | 0 | 49 | 109 |

ROUGE-L measures lexical overlap, not factual accuracy. The GGUF run differs in runtime, hardware and latency measurement scope, and its export lineage is unconfirmed; the difference is not an isolated quantization effect.

## Reproduce analysis without running any models

From the repository root, using Python 3.11 (standard library only):

```powershell
python evaluation/analyze_all_models.py --out evaluation/review_reproduced
```

Use a fresh output directory; the script refuses to overwrite existing blind-review CSVs. It checks all 207 joined rows against the source result files and checks the paired results SHA256 and protocol metadata. The `.gitattributes` file preserves JSONL bytes, including original Windows line endings. Do not reformat these artifacts.

## Reproduce inference (optional; not needed for reviewing completed results)

The tested setup was Windows x64, Python 3.11.3, RTX 4060 Laptop GPU (CUDA 12.8 runtime), Intel Core i9-13950HX (8 CPU threads for GGUF). Keep model weights and the virtual environment outside the repository. Use the M3 adapter directory containing `adapter_config.json`, `adapter_model.safetensors`, and tokenizer files.

From a clean external virtual environment:

```powershell
python -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r evaluation/requirements-eval.txt --only-binary=llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
python -m pip check
```

The pinned llama-cpp-python 0.3.19 initialized successfully on the test machine; 0.3.38 failed at backend initialization with Windows error 0xc000001d. Other platforms may require different installation steps. The versions document direct dependencies rather than a complete transitive lockfile.

```powershell
python evaluation/smoke_test.py --adapter "C:/path/to/adapter"
python evaluation/evaluate.py --adapter "C:/path/to/adapter" --limit 3
python evaluation/evaluate.py --adapter "C:/path/to/adapter"
python evaluation/evaluate_gguf.py --model-dir "C:/path/to/gguf" --download-only
python evaluation/evaluate_gguf.py --model-dir "C:/path/to/gguf" --adapter "C:/path/to/adapter" --limit 3
python evaluation/evaluate_gguf.py --model-dir "C:/path/to/gguf" --adapter "C:/path/to/adapter"
```

Run inference in a separate clean working copy with the generated result JSONL and matching metadata/summary files removed from that copy only; preserve the committed experiment. The scripts resume existing results only if metadata matches. For exact reproduction use the recorded base model revision `2672b588848527e456d320c11926c794539f47d5` and GGUF revision `8da25581d2ddcf354f8688c2c476ff9f7b2da7d5`; the inference scripts resolve the available model revision on initial download/load, so verify the produced metadata against these values rather than assuming the remote default has not changed. The GGUF SHA256 and adapter hashes are in the metadata.

## Files

- `evaluate.py`: paired LoRA-off/LoRA-on evaluation, fixed dataset hash and grouped test split checks.
- `evaluate_gguf.py`: CPU evaluation with matched prompt token IDs and GGUF type verification.
- `smoke_test.py`: unscored GPU sanity check, not an automated unit test.
- `results.jsonl`, `results.quantized.jsonl`, `results.all_models.jsonl`: raw paired, GGUF and joined outputs. Each run has its metadata and summary.
- `review_all_models/analysis_summary.json`, `flagged_cases.csv`: automatic analysis and diagnostic flags.
- `rubric.md`, `final_analysis_report.md`: scoring protocol and report-ready findings.

## Human review (pending)

Two independent reviewers should score the same 90 answers (30 questions × three variants), using the rubric. Generate fresh forms with the offline analysis command above if needed, or use the already prepared local `review_all_models/reviewer_A.csv` and `reviewer_B.csv`. Send each reviewer only their own form and rubric; do not share `blind_key.csv` or model-labeled results before ratings are returned. Keep the local forms and key out of this initial commit (ignored by `evaluation/.gitignore`). They can be regenerated deterministically; do not regenerate over completed ratings. After scoring, report per-model means, valid counts and agreement, and document the actual reviewer count. No ratings have been invented.

## M5 handoff (pending)

Confirm that the evaluated GGUF was exported from the adapter with `adapter_model.safetensors` SHA256 `0c952bbb592734b875e792ae0cd9519be7948870c1b62d90ffa8d269079ddac1`, and record the merge/export settings. A matching local adapter hash alone does not establish the GGUF's provenance. Share the automatic findings and limitations with M3/M5 and the team lead for the notebook, report and acceptance decision.
