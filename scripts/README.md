# scripts/

| Script | Owner | Input | Output |
|---|---|---|---|
| `collect_interviews.py` | M1 | Source website | `data/raw/*.json`, `data/sources.json` |
| `prepare_dataset.py` | M2 | `data/raw/*.json` | `data/elon_qa.json` |
| `export_model.py` | M5 | LoRA checkpoint | GGUF Q4_K_M on Hugging Face |

Every script must run from the repository root, e.g. `python scripts/collect_interviews.py`.
