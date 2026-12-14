"""HTTP contract shared by the CPU service and the isolated UI development server."""

import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager, asynccontextmanager
from threading import Lock
from time import perf_counter_ns
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app import config


class ChatRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    question: str = Field(min_length=1, max_length=2000)
    max_new_tokens: int = Field(default=256, ge=1, le=512)
    temperature: float = Field(default=0.7, ge=0, le=1.5)
    seed: int = Field(default_factory=lambda: secrets.randbits(32))

    @field_validator("question")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question cannot be blank")
        return value


class ChatResponse(BaseModel):
    answer: str
    latency_ms: int = Field(ge=0)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    model: str
    base_model: str = config.BASE_MODEL_ID
    quantization: str = config.QUANTIZATION


Generate = Callable[[ChatRequest], str]


def create_app(
    load: Callable[[], AbstractContextManager[Generate]],
    *,
    model_id: str,
    title: str = "Talk Like Elon",
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        with load() as generate:
            app.state.generate = generate
            yield

    app = FastAPI(title=title, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )
    inference_lock = Lock()

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Avoid reflecting prompts or non-JSON values such as NaN in validation errors.
        detail = [
            {key: error[key] for key in ("loc", "msg", "type")}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.get("/health")
    async def health() -> HealthResponse:
        return HealthResponse(model=model_id)

    @app.post("/chat")
    def chat(body: ChatRequest) -> ChatResponse:
        """Generate a single independent answer. Latency excludes queue and network time."""
        # A sync route runs off the event loop. Only one thread may use this context.
        with inference_lock:
            start = perf_counter_ns()
            try:
                answer = app.state.generate(body)
            except Exception as exc:
                raise HTTPException(500, "Answer generation failed.") from exc
            elapsed_ms = (perf_counter_ns() - start) // 1_000_000
        return ChatResponse(answer=answer, latency_ms=elapsed_ms)

    return app
