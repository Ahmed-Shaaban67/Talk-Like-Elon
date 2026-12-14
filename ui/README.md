# Interview studio

From the repository root, run `node ui/server.mjs` (Node 22+, no npm dependencies). Open http://localhost:3000 or open port **3000** from the Codespaces Ports panel.

The studio forwards requests to the M6 FastAPI service at `http://127.0.0.1:8000`. In a checkout that includes both M6 and M7, open a fresh Codespace. The dev container installs the runtime requirements and sets M5's public model ID and GGUF filename. In a second terminal run:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Wait for application startup (the first launch downloads about 1.8 GiB). Keep the studio's **API base URL** blank. Check that `curl -fsS http://localhost:3000/api/health` returns model `thehobaa/talk-like-elon`, then ask a question in the studio. For the real API smoke test run `python scripts/smoke_api.py http://127.0.0.1:8000` without `--mock`.

Set the server environment variable `API_BASE_URL` to proxy to a different backend. Alternatively, enter a browser-accessible base URL in **Settings**; cross-origin servers must allow the studio's origin via CORS. Clear the field to restore the proxy. Only settings are saved locally. Answers remain on screen until reload; previous questions are never sent with a request.

Without a backend the studio reports **API offline**; it does not simulate model output.
