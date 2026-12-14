"""Production entry point. Only the team's published GGUF may be served here."""

from collections.abc import Iterator
from contextlib import closing, contextmanager

from huggingface_hub import hf_hub_download
from llama_cpp import LLAMA_DEFAULT_SEED, LLAMA_FTYPE_MOSTLY_Q4_K_M, Llama

from app import config
from app.api import ChatRequest, Generate, create_app


@contextmanager
def load_model() -> Iterator[Generate]:
    if not config.HF_REPO_ID or not config.GGUF_FILENAME:
        raise RuntimeError(
            "Missing M5 model handoff. Set HF_REPO_ID and GGUF_FILENAME "
            "to the team's public Q4_K_M export. See app/README.md."
        )
    if not config.GGUF_FILENAME.lower().endswith(".gguf"):
        raise RuntimeError("GGUF_FILENAME must name a .gguf file.")

    path = hf_hub_download(
        repo_id=config.HF_REPO_ID, filename=config.GGUF_FILENAME, token=False
    )
    # Allow up to 2000 four-byte characters plus the template and 512 output tokens.
    with closing(
        Llama(
            model_path=path,
            n_gpu_layers=0,
            n_ctx=9216,
            chat_format="chatml",
            verbose=False,
        )
    ) as model:
        if model.metadata.get("general.architecture") != "qwen2":
            raise RuntimeError("Expected the Qwen2.5 architecture used by M3.")
        if model.metadata.get("general.file_type") != str(LLAMA_FTYPE_MOSTLY_Q4_K_M):
            raise RuntimeError("Expected GGUF quantization Q4_K_M.")

        def generate(body: ChatRequest) -> str:
            model.reset()
            result = model.create_chat_completion(
                messages=[
                    {"role": "system", "content": config.SYSTEM_PROMPT},
                    {"role": "user", "content": body.question},
                ],
                max_tokens=body.max_new_tokens,
                temperature=body.temperature,
                # The uint32 all-ones value means random in llama.cpp.
                seed=body.seed % LLAMA_DEFAULT_SEED,
            )
            return result["choices"][0]["message"]["content"]

        yield generate


app = create_app(load_model, model_id=config.HF_REPO_ID)
