# API Contract — M6 · M7

Status: **DRAFT** — follows the official assignment; do not change the shape. Approve by M6 and M7.

## `GET /health`

```json
{
  "status": "ok",
  "model": "<HF_REPO_ID>",
  "base_model": "<BASE_MODEL_ID>",
  "quantization": "Q4_K_M"
}
```

## `POST /chat`

Request:

```json
{
  "question": "What about Mars?",
  "max_new_tokens": 128,
  "temperature": 0.7,
  "seed": 42
}
```

Response `200`:

```json
{
  "answer": "Generated answer...",
  "latency_ms": 4200
}
```

## Rules

- Request/response validated with Pydantic.
- Input limits (question length, `max_new_tokens`, `temperature` ranges): **copy exactly from the assignment PDF** — TBD here.
- Invalid input → `422` (FastAPI default validation error).
- Each request is independent; no conversation history.
- `latency_ms` = generation time in milliseconds (integer).
- Base URL in the UI must be configurable (Codespaces forwards ports to a different URL).

## Mock first

M6 ships a mock `/chat` returning a fixed answer on day 1–2 so M7 can build the UI before the real model exists.
