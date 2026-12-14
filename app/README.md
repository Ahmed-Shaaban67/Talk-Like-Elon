# FastAPI handoff · M6 to M7

Run commands from the **repository root**, using Python 3.12 on x86-64. The
frontend and devcontainer stay on M7's branch. This branch has two independent
entry points. Only `app.main:app` is for submission.

## Start UI development now

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn scripts.mock_api:app --host 127.0.0.1 --port 8000
```

On Windows PowerShell activate with `.\.venv\Scripts\Activate.ps1`, or run
`.\.venv\Scripts\python.exe -m pip` and `.\.venv\Scripts\uvicorn.exe` directly.
The fixture uses the real validation, response schemas and CORS middleware.
It needs no credentials or weights. Its model ID is `mock/ui-only` and every
answer starts with `[MOCK]`. All other metadata describes the intended target.
Keep the fixture local and exclude its output from screenshots and measurements.

In a second terminal, run `python scripts/smoke_api.py --mock`. Open
[Swagger UI](http://127.0.0.1:8000/docs) to experiment. Stop the server
with Ctrl+C before starting another entry point on port 8000.

## Browser contract

Store the base URL once in the UI. Use `http://127.0.0.1:8000` locally and the
public HTTPS URL of the forwarded port 8000 for Codespaces. Send JSON with
`Content-Type: application/json` and no cookies or bearer tokens. By default
all browser origins can call this public API. To restrict them, set
`CORS_ORIGINS` to a comma-separated list of exact UI origins before startup.

- `GET /health` returns `status` (ok), `model` (HF repo ID), `base_model`
  (Qwen/Qwen2.5-3B-Instruct) and `quantization` (Q4_K_M).
- `POST /chat` accepts one question at a time. Send only the fields below.
  Omit unused options. Sending null, booleans or quoted numbers fails validation.

| Field | JSON type | Accepted input | Default |
|---|---|---|---|
| question | string | 1–2000 characters, must contain non-whitespace | required |
| max_new_tokens | integer | 1–512 | 256 |
| temperature | number | 0–1.5 | 0.7 |
| seed | integer | any integer | fresh random seed |

```javascript
async function ask(baseURL, question, maxTokens = 256, temperature = 0.7) {
  const response = await fetch(baseURL + "/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question, max_new_tokens: Number(maxTokens), temperature: Number(temperature)
    })
  });
  if (!response.ok) {
    throw new Error(response.status === 422 ? "Check your question and settings." : "API error.");
  }
  return response.json(); // { answer: string, latency_ms: integer }
}
```

Integer seeds are mapped modulo 4294967295 to avoid the native engine's reserved
random-seed value. Standard values such as 0 and 42 pass through unchanged.

Catch network and HTTP failures in the UI. Display the answer as plain text,
show `latency_ms` next to it and label it as an AI simulation. The API can
return 422 with a `detail` array or 500 with a generic `detail` string.
Never send earlier messages. A long generation can take time on CPU.

## Production checklist for M5, M6 and M7

1. M5 supplies the public HF repository ID and exact filename of the merged
   team checkpoint, including any subdirectory. Confirm its provenance, base,
   tokenizer and template against M3. Architecture and quantization checks
   alone cannot identify a fine-tuned checkpoint.
2. M6 sets those public strings as defaults in `app/config.py` before the
   final submission so a clean checkout starts with one command. For an
   initial test set the environment variables `HF_REPO_ID` and `GGUF_FILENAME`.
   The official process fails at startup until both are configured. It never
   switches to the fixture. The anonymous download uses the HF cache outside
   Git. Do not commit weights, tokens or the cache.
3. M7 sets up a Python 3.12 Linux x86-64 devcontainer. Install
   `python -m pip install -r requirements.txt` on creation and forward port
   8000. The requirements select a prebuilt CPU wheel. Ensure the container
   has the OpenMP runtime (`libgomp1` on Debian) and enough RAM and disk for
   the GGUF, cache and context. Run one worker. Each extra process loads a
   separate model.
4. Run the official command and make the forwarded port public. Confirm that
   the public URL works without signing in. Use it in the UI and smoke test.

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Tests and report evidence

```bash
python -m pip install -r tests/requirements-api.txt
python -m pytest -q tests/test_api.py
```

The offline suite replaces the download and inference engine. To run the
other members' tests too, install `scripts/requirements-collect.txt` and run
`python -m pytest -q`.

With the **real** service running in a fresh Codespace, use a second terminal.
Replace the URL with the public port URL, without a path or query string.

```bash
python scripts/smoke_api.py https://YOUR-CODESPACE-8000.app.github.dev --output outputs/api-evidence.json
```

The script checks Swagger UI, model metadata, seven invalid requests and
two valid calls. It saves both request/response pairs, including the server's
measured latency, plus the UTC time and URL. It rejects the mock and avoids
overwriting existing results. Verify the HF ID, save the real examples in the
report and capture the UI separately. The two calls are:

```json
{"question":"What do you think about Mars?","max_new_tokens":128,"temperature":0.0,"seed":42}
```
```json
{"question":"How would you explain first principles thinking to a student?"}
```

### Deployment text for the report

FastAPI loads a single GGUF during application startup using Hugging Face Hub
and llama-cpp-python on CPU. It checks the Qwen2 architecture and Q4_K_M file
type. Each request starts with a reset context and a ChatML prompt containing
M3's system message and the current question. A lock serializes access to
the model while the health endpoint stays responsive. The server measures
elapsed time with a monotonic clock from context reset through generation
and answer extraction, rounded down to whole milliseconds. The measurement
excludes startup, download, request validation, lock wait, serialization,
network transit and UI rendering.

Add the verified Hugging Face link, Codespace machine details, both measured
examples and the UI screenshot after the live run.
