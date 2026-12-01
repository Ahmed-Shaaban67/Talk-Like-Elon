# Model Contract — M3 · M4 · M5 · M6

Status: **DRAFT** — fill the TBD fields, then approve by PR review from M3, M4, M5, M6.

## 1. Model decisions

| Item | Value |
|---|---|
| Base model (HF ID) | TBD (instruction-tuned, 1B–4B; candidate: Llama 3.2 3B Instruct) |
| Fine-tuning method | Unsloth + LoRA |
| Chat template | The base model's own template |
| System prompt | TBD — identical in training, evaluation and the API |
| Export format | GGUF |
| Quantization | Q4_K_M |
| Hosting | Hugging Face (public) |
| Inference | CPU |

## 2. M3 → M5 handoff

- LoRA checkpoint link (Drive/HF), base model ID, training config (epochs, LR, rank, seed), commit hash of `notebook.ipynb`.

## 3. M5 → M6 handoff (goes into `app/config.py`)

```python
HF_REPO_ID     = "<owner>/<repo>"
GGUF_FILENAME  = "<name>.Q4_K_M.gguf"
BASE_MODEL_ID  = "<base model HF id>"
QUANTIZATION   = "Q4_K_M"
SYSTEM_PROMPT  = "..."
```

Acceptance: M6 downloads the file and gets an answer on CPU in Codespaces.

## 4. Evaluation protocol (M4)

- Uses only `split == "test"` from `data/elon_qa.json`.
- Compares: base model vs fine-tuned (and fine-tuned vs quantized GGUF).
- Same prompts, same generation settings (`temperature`, `max_new_tokens`, `seed`) for every model.
- Metrics / rubric: _defined by M4 in `evaluation/rubric.md`._
