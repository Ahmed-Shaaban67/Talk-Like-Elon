# scripts/

| Script | Owner | Input | Output |
|---|---|---|---|
| `collect_interviews.py` | M1 | Source website | `data/raw/*.json`, `data/sources.json` |
| `validate_raw.py` | M1 | `data/raw/*.json`, `data/sources.json` | pass / fail report |
| `reference_2026-12-02.json` | M1 | — | expected counts/hashes for `validate_raw.py --reference` |
| `prepare_dataset.py` | M2 | `data/raw/*.json` | `data/elon_qa.json` |
| `export_model.py` | M5 | LoRA checkpoint | GGUF Q4_K_M on Hugging Face |

Every script must run from the repository root, e.g. `python scripts/collect_interviews.py`.
