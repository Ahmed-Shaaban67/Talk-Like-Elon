# Architecture

## End-to-end flow

```
[Interview website]
        │  M1: collect_interviews.py
        ▼
data/raw/<interview_id>.json  +  data/sources.json
        │  M2: prepare_dataset.py
        ▼
data/elon_qa.json  (question, answer, interview_id, group_id, split)
        │  M3: notebook.ipynb (Unsloth + LoRA)
        ▼
LoRA checkpoint ──► M4: evaluation (base vs fine-tuned)
        │  M5: merge + export
        ▼
GGUF Q4_K_M on Hugging Face
        │  M6: app/main.py loads model on CPU
        ▼
FastAPI: GET /health, POST /chat
        │  M7
        ▼
Web UI in ui/  (runs inside GitHub Codespaces)
```

## Where things run

| Stage | Environment |
|---|---|
| Collection, dataset prep | Any laptop (Python) |
| Fine-tuning, export | Colab / Kaggle GPU |
| Backend + UI | GitHub Codespaces, CPU only |

## Design principles

- Each stage reads only the documented output of the previous stage (see contracts).
- Each `/chat` request is independent — no conversation history.
- Configuration (model repo, filename) lives in `app/config.py`, never hard-coded in logic.
