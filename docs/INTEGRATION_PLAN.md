# Integration Plan

## Handoffs

| From → To | Deliverable | Accepted when |
|---|---|---|
| M1 → M2 | Raw interviews + `sources.json` | M2 parses all files without manual fixes |
| M2 → M3 | `data/elon_qa.json` with fixed split | M3 loads it in the notebook |
| M2 → M4 | Test split | M4 runs baseline on it |
| M3 → M4/M5 | LoRA checkpoint + config | M4 evaluates, M5 exports it |
| M4 → M3/M5 | Results + failure cases | Shared in `evaluation/` |
| M5 → M6 | HF link + GGUF filename | M6 runs inference on CPU |
| M6 → M7 | Working API + `requirements.txt` | UI calls `/chat` successfully |
| M7 → Team | UI + Codespaces | Fresh Codespace runs end-to-end |

Every handoff message includes: path/link, commit hash or version, how to run it, known issues.

## Timeline (adapted from the handbook)

| Dates | Focus |
|---|---|
| Dec 1–2 | Repo setup, contracts approved, first dataset, API skeleton + mock UI |
| Dec 3–5 | Base model choice, baseline eval, LoRA fine-tuning |
| Dec 6–8 | Base vs fine-tuned eval, GGUF Q4_K_M export, upload to HF |
| Dec 9–11 | Real model in FastAPI, UI wired to API, Codespaces |
| Dec 12–13 | Full system testing, results, report |
| Dec 14 | Fresh-Codespace test, final review |
| Dec 15 | Submission (Team ID + repo link) |
