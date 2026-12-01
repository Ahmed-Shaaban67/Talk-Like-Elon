# File Ownership

Owner = responsible for reviewing and coordinating changes. Others may contribute via PR.

| Path | Owner | Notes |
|---|---|---|
| `scripts/collect_interviews.py` | M1 | |
| `data/sources.json`, `data/raw/` | M1 | |
| `scripts/prepare_dataset.py` | M2 | |
| `data/elon_qa.json` | M2 | Official path — do not rename |
| `notebook.ipynb` | M3 | Official path; M4/M5 coordinate through M3 |
| `evaluation/` | M4 | |
| `scripts/export_model.py` | M5 | |
| `app/main.py` | M6 | Official path |
| `app/config.py` | M6 + M5 | M5 supplies HF repo ID and GGUF filename |
| `requirements.txt` | M6 | Runtime deps only |
| `ui/` | M7 | |
| `.devcontainer/` | M7 + M6 | |
| `tests/test_data.py` | M2 | |
| `tests/test_api.py` | M6 | |
| `README.md`, `docs/` | M1 (coordinator) | Contract changes need all parties |
| `report.pdf` | Whole team | Assembler: TBD |

Placeholder files for `app/main.py`, `notebook.ipynb`, etc. are intentionally **not** created in `main`, so owners can add them on their own branch without merge conflicts.
