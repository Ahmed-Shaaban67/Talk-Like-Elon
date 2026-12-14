"""Deployment settings. Keep the base model and prompt aligned with M3."""

import os

# M5 supplies these two public values after exporting the team's adapter.
HF_REPO_ID = os.getenv("HF_REPO_ID", "").strip()
GGUF_FILENAME = os.getenv("GGUF_FILENAME", "").strip()

BASE_MODEL_ID = "Qwen/Qwen2.5-3B-Instruct"
QUANTIZATION = "Q4_K_M"
SYSTEM_PROMPT = (
    "Answer questions in a conversational style inspired by Elon Musk. "
    "Do not claim to be Elon Musk."
)

# Public, credential-free API. M7 can restrict browser origins at deployment.
CORS_ORIGINS = [
    item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()
]
