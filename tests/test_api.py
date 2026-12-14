"""Exercise the production lifespan and routes without downloading weights."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock, call

import pytest
from fastapi.testclient import TestClient
from llama_cpp.llama_chat_format import format_chatml

from app import config, main
from app.api import create_app
from scripts.mock_api import app as mock_app

REPO = "test-only/fixture"
FILE = "fixture.Q4_K_M.gguf"


def completion(text):
    return {"choices": [{"message": {"content": text}}]}


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setattr(config, "HF_REPO_ID", REPO)
    monkeypatch.setattr(config, "GGUF_FILENAME", FILE)
    monkeypatch.setattr(config, "CORS_ORIGINS", ["https://ui.example"])
    monkeypatch.setattr(main, "hf_hub_download", Mock(return_value="cached.gguf"))
    llama = Mock()
    monkeypatch.setattr(main, "Llama", llama)
    model = llama.return_value
    model.metadata = {"general.architecture": "qwen2", "general.file_type": "15"}
    model.create_chat_completion.return_value = completion("A test answer.")
    return model


@pytest.fixture
def client(engine):
    with TestClient(create_app(main.load_model, model_id=REPO)) as client:
        yield client


def test_startup_once_health_docs_and_shutdown(engine):
    with TestClient(create_app(main.load_model, model_id=REPO)) as client:
        main.hf_hub_download.assert_called_once_with(
            repo_id=REPO, filename=FILE, token=False
        )
        assert client.get("/health").json() == {
            "status": "ok",
            "model": REPO,
            "base_model": "Qwen/Qwen2.5-3B-Instruct",
            "quantization": "Q4_K_M",
        }
        assert "Swagger UI" in client.get("/docs").text
        assert set(client.get("/openapi.json").json()["paths"]) == {"/health", "/chat"}
        for _ in range(2):
            assert client.post("/chat", json={"question": "Why?"}).status_code == 200
        main.Llama.assert_called_once_with(
            model_path="cached.gguf",
            n_gpu_layers=0,
            n_ctx=9216,
            chat_format="chatml",
            verbose=False,
        )
        main.hf_hub_download.assert_called_once()
        engine.close.assert_not_called()
    engine.close.assert_called_once()


def test_prompt_matches_training():
    path = Path(__file__).resolve().parents[1] / "experiments/m3/experiment.json"
    experiment = json.loads(path.read_text(encoding="utf-8"))
    assert config.SYSTEM_PROMPT == experiment["system_prompt"]
    assert config.BASE_MODEL_ID == experiment["base_model"]
    chat = format_chatml(
        messages=[
            {"role": "system", "content": config.SYSTEM_PROMPT},
            {"role": "user", "content": "Why?"},
        ]
    )
    assert chat.prompt == (
        f"<|im_start|>system\n{config.SYSTEM_PROMPT}<|im_end|>\n"
        "<|im_start|>user\nWhy?<|im_end|>\n<|im_start|>assistant\n"
    )


def test_defaults_and_no_history(client, engine, monkeypatch):
    monkeypatch.setattr("app.api.secrets.randbits", lambda bits: 101)
    first = client.post(
        "/chat",
        json={"question": "Mars?", "temperature": 0, "seed": 0, "max_new_tokens": 128},
    )
    assert first.status_code == 200
    assert set(first.json()) == {"answer", "latency_ms"}
    assert first.json()["answer"] == "A test answer."
    assert type(first.json()["latency_ms"]) is int and first.json()["latency_ms"] >= 0
    assert client.post("/chat", json={"question": "What did I ask?"}).status_code == 200
    system = {"role": "system", "content": config.SYSTEM_PROMPT}
    assert engine.create_chat_completion.call_args_list == [
        call(
            messages=[system, {"role": "user", "content": "Mars?"}],
            max_tokens=128,
            temperature=0.0,
            seed=0,
        ),
        call(
            messages=[system, {"role": "user", "content": "What did I ask?"}],
            max_tokens=256,
            temperature=0.7,
            seed=101,
        ),
    ]
    assert engine.reset.call_count == 2


@pytest.mark.parametrize("limit,temp", [(1, 0), (512, 1.5)])
def test_valid_boundaries(client, engine, limit, temp):
    body = {
        "question": "🚀" * 2000,
        "max_new_tokens": limit,
        "temperature": temp,
        "seed": -7,
    }
    assert client.post("/chat", json=body).status_code == 200
    args = engine.create_chat_completion.call_args.kwargs
    assert (args["max_tokens"], args["temperature"], args["seed"]) == (
        limit,
        temp,
        (2**32 - 1) - 7,
    )


@pytest.mark.parametrize(
    "invalid",
    [
        {"question": x}
        for x in ("", " \t\n", "a" * 2001, "x" * 2000 + " ", None, 7, False)
    ]
    + [{"max_new_tokens": x} for x in (0, 513, -1, 1.2, 1.0, "42", None, True)]
    + [{"temperature": x} for x in (-0.01, 1.51, "0.7", None, False)]
    + [{"seed": x} for x in (1.2, "42", False, None)]
    + [{"history": []}],
)
def test_invalid_fields(client, engine, invalid):
    response = client.post("/chat", json={"question": "Test?", **invalid})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", next(iter(invalid))]
    engine.create_chat_completion.assert_not_called()


@pytest.mark.parametrize(
    "raw", ["{}", "{", "null", '{"question":"Test","temperature":1e999}']
)
def test_invalid_json_or_missing_question(client, raw):
    response = client.post(
        "/chat", content=raw, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("key", ["HF_REPO_ID", "GGUF_FILENAME"])
def test_unconfigured_fails_before_download(engine, monkeypatch, key):
    monkeypatch.setattr(config, key, "")
    with pytest.raises(RuntimeError, match="M5"), TestClient(main.app):
        pytest.fail("An unconfigured server must not start")
    main.hf_hub_download.assert_not_called()


@pytest.mark.parametrize("key", ["general.architecture", "general.file_type"])
def test_wrong_model_closed_before_serving(engine, key):
    engine.metadata[key] = "wrong"
    with pytest.raises(RuntimeError, match="Expected"), TestClient(main.app):
        pytest.fail("An incompatible file must not be served")
    engine.close.assert_called_once()


def test_cors(client):
    headers = {
        "Origin": "https://ui.example",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    response = client.options("/chat", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == headers["Origin"]
    headers["Origin"] = "https://other.example"
    assert client.options("/chat", headers=headers).status_code == 400


def test_generation_failure_recovers(client, engine):
    engine.create_chat_completion.side_effect = [
        RuntimeError("private details"),
        completion("OK"),
    ]
    response = client.post("/chat", json={"question": "First?"})
    assert response.status_code == 500 and "private details" not in response.text
    assert client.post("/chat", json={"question": "Next?"}).json()["answer"] == "OK"


def test_concurrent_requests_are_serialized(client, engine):
    entered = Event()
    release = Event()
    overlapping = Event()

    def generate(messages, **kwargs):
        question = messages[-1]["content"]
        if question == "first":
            entered.set()
            assert release.wait(timeout=5)
        elif not release.is_set():
            overlapping.set()
        return completion(question)

    engine.create_chat_completion.side_effect = generate
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, "/chat", json={"question": "first"})
        assert entered.wait(timeout=5)
        second = pool.submit(client.post, "/chat", json={"question": "second"})
        try:
            assert client.get("/health").status_code == 200
            assert not overlapping.wait(timeout=0.15)
        finally:
            release.set()
        assert [r.result().json()["answer"] for r in (first, second)] == [
            "first",
            "second",
        ]
        assert first.result().json()["latency_ms"] >= 140


def test_mock_is_explicit_and_does_not_load_weights(engine):
    with TestClient(mock_app) as client:
        assert client.get("/health").json()["model"] == "mock/ui-only"
        assert (
            client.post("/chat", json={"question": "UI?"})
            .json()["answer"]
            .startswith("[MOCK]")
        )
        assert client.post("/chat", json={"question": " "}).status_code == 422
    main.hf_hub_download.assert_not_called()
