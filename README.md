# Talk Like Elon

Fine-tune a small instruction-tuned LLM (1B–4B parameters) on Elon Musk interview data, quantize it to GGUF (Q4_K_M), host it on Hugging Face, and serve it on CPU through a FastAPI backend and a web UI.

**Deadline:** 15 December 2026 · **Team size:** 7

## Pipeline

```
Interviews → Raw transcripts → Q&A dataset → LoRA fine-tuning → Evaluation
          → GGUF Q4_K_M → Hugging Face → FastAPI (CPU) → Web UI
   M1            M2              M3             M4        M5         M6        M7
```

## Repository layout

| Path | Purpose | Owner |
|---|---|---|
| `data/sources.json` | Source manifest for every interview | M1 |
| `data/raw/` | Raw transcripts (git-ignored until redistribution rights are confirmed) | M1 |
| `data/elon_qa.json` | Final Q&A dataset (**official path**) | M2 |
| `scripts/` | Collection / dataset / export scripts | M1, M2, M5 |
| `notebook.ipynb` | Fine-tuning notebook (**official path**) | M3 |
| `evaluation/` | Evaluation protocol, scripts, results | M4 |
| `app/main.py`, `app/config.py` | FastAPI backend (**official paths**) | M6 |
| `requirements.txt` | Runtime dependencies (**official path**) | M6 |
| `ui/` | Web interface | M7 |
| `.devcontainer/` | GitHub Codespaces config | M7 + M6 |
| `docs/` | Team contracts and workflow | M1 (coordination) |
| `report.pdf` | Final report (**official path**) | Whole team |

## Read before you start

1. [`docs/TEAM_WORKFLOW.md`](docs/TEAM_WORKFLOW.md) — branches, commits, pull requests
2. [`docs/FILE_OWNERSHIP.md`](docs/FILE_OWNERSHIP.md) — who owns which file
3. The contract for your interface: [Data](docs/DATA_CONTRACT.md) · [Model](docs/MODEL_CONTRACT.md) · [API](docs/API_CONTRACT.md)
4. [`docs/INTEGRATION_PLAN.md`](docs/INTEGRATION_PLAN.md) — handoffs and timeline

## Hard rules

- No model weights, virtual environments, API keys or tokens in this repository.
- The final model lives on Hugging Face only.
- Never rename or move the official paths marked above.

## Running the app

See the [FastAPI setup and UI handoff](app/README.md) for installation, the local UI fixture, the official CPU command and the Codespaces smoke test.
