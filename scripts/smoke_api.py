"""Verify a running API. Optionally record the two live examples for the report."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

EXAMPLES = [
    {
        "question": "What do you think about Mars?",
        "max_new_tokens": 128,
        "temperature": 0.0,
        "seed": 42,
    },
    {"question": "How would you explain first principles thinking to a student?"},
]


def request(url, body=None, expected=200):
    data = None if body is None else json.dumps(body).encode()
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=300)
    except HTTPError as error:
        response = error
    with response:
        if response.status != expected:
            raise SystemExit(
                f"{url} expected HTTP {expected}, received {response.status}"
            )
        if url.endswith("/docs"):
            if b"SwaggerUIBundle" not in response.read():
                raise SystemExit("Swagger UI missing. Check port visibility.")
            return
        if response.headers.get_content_type() != "application/json":
            raise SystemExit("Expected JSON. Check the base URL and port visibility.")
        return json.load(response)


def check(base, mock):
    request(base + "/docs")
    health = request(base + "/health")
    if (
        set(health) != {"status", "model", "base_model", "quantization"}
        or health["status"] != "ok"
        or health["quantization"] != "Q4_K_M"
        or health["base_model"] != "Qwen/Qwen2.5-3B-Instruct"
        or health["model"].count("/") != 1
    ):
        raise SystemExit("Unexpected health metadata")
    if (health["model"] == "mock/ui-only") != mock:
        raise SystemExit("Wrong server mode. Use --mock only for UI development.")

    for invalid in (
        {"question": ""},
        {"question": "x" * 2001},
        {"max_new_tokens": 0},
        {"max_new_tokens": 513},
        {"temperature": -0.1},
        {"temperature": 1.6},
        {"seed": "42"},
    ):
        request(base + "/chat", {"question": "Test?", **invalid}, expected=422)

    examples = []
    for body in EXAMPLES:
        result = request(base + "/chat", body)
        if (
            set(result) != {"answer", "latency_ms"}
            or type(result["latency_ms"]) is not int
            or result["latency_ms"] < 0
            or not isinstance(result["answer"], str)
            or not result["answer"].strip()
            or result["answer"].startswith("[MOCK]") != mock
        ):
            raise SystemExit("Unexpected /chat response")
        examples.append({"request": body, "response": result})

    return {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "base_url": base,
        "health": health,
        "examples": examples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8000")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Require the UI fixture")
    mode.add_argument(
        "--output", type=Path, help="Save real examples to a new JSON file"
    )
    args = parser.parse_args()
    try:
        result = check(args.url.rstrip("/"), args.mock)
    except (URLError, TimeoutError) as exc:
        raise SystemExit(f"API unreachable or timed out: {exc}") from exc
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as out:
            out.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
