"""Thin model adapter for Apertus.

All model calls in this repo go through this module. Configuration is read
from environment variables (loaded from `.env`); no keys live in code.

Expects an OpenAI-compatible `/chat/completions` endpoint at APERTUS_BASE_URL,
e.g. a hosted vLLM endpoint or a local `mlx_lm.server` (http://localhost:8080/v1).
APERTUS_API_KEY is optional: local servers usually need none.

`embed()` runs the local embedding model for retrieval (knowledge/), so that
model calls stay in this one module as well. No external API is used for it.
"""

from __future__ import annotations

import os
import threading
from functools import lru_cache
from typing import TYPE_CHECKING, Any

import requests
from dotenv import load_dotenv

if TYPE_CHECKING:
    import numpy as np

load_dotenv()

DEFAULT_TIMEOUT_S = 120
DEFAULT_EMBEDDING_MODEL = "BAAI/bge-m3"


class ModelConfigError(RuntimeError):
    """Raised when required model settings are missing."""


def _config(small: bool = False) -> tuple[str, str, str]:
    base_url = os.getenv("APERTUS_BASE_URL", "").rstrip("/")
    api_key = os.getenv("APERTUS_API_KEY", "")
    model = os.getenv("APERTUS_MODEL_SMALL" if small else "APERTUS_MODEL", "")
    missing = [
        name
        for name, value in (
            ("APERTUS_BASE_URL", base_url),
            ("APERTUS_MODEL_SMALL" if small else "APERTUS_MODEL", model),
        )
        if not value
    ]
    if missing:
        raise ModelConfigError(
            f"Missing settings in .env: {', '.join(missing)} (see .env.example)"
        )
    return base_url, api_key, model


def is_configured(small: bool = False) -> bool:
    """Return True if all settings for the chosen model are present."""
    try:
        _config(small)
        return True
    except ModelConfigError:
        return False


def chat(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    *,
    small: bool = False,
    **params: Any,
) -> dict[str, Any]:
    """Send a chat request and return the first choice's message.

    Args:
        messages: OpenAI-style messages, e.g. [{"role": "user", "content": "Hi"}].
        tools: Optional OpenAI-style tool definitions.
        small: Use APERTUS_MODEL_SMALL (8B) instead of APERTUS_MODEL (70B).
        **params: Extra request fields (e.g. temperature, max_tokens).

    Returns:
        The assistant message dict (keys like "content", "tool_calls").
    """
    base_url, api_key, model = _config(small)
    payload: dict[str, Any] = {"model": model, "messages": messages, **params}
    if tools:
        payload["tools"] = tools

    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    response = requests.post(
        f"{base_url}/chat/completions",
        headers=headers,
        json=payload,
        timeout=float(os.getenv("APERTUS_TIMEOUT_S") or DEFAULT_TIMEOUT_S),
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]


# --- Embeddings (local) ----------------------------------------------------------
def embedding_model_name() -> str:
    """Embedding model from EMBEDDING_MODEL, default BAAI/bge-m3 (multilingual)."""
    return os.getenv("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL


_embedder_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load_embedder(name: str) -> Any:
    # Imported lazily: torch takes seconds to load and is only needed for RAG.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(name)


def _embedder(name: str) -> Any:
    # The lock stops a warm-up thread and a first question loading it twice.
    with _embedder_lock:
        return _load_embedder(name)


def embed(texts: list[str], *, query: bool = False) -> np.ndarray:
    """Return L2-normalised embeddings, one row per text.

    Args:
        texts: Passages to index, or a search query.
        query: True for search queries. e5 models need different prefixes for
            queries and passages; bge-m3 needs none.
    """
    name = embedding_model_name()
    if "e5" in name.lower():
        texts = [("query: " if query else "passage: ") + t for t in texts]
    return _embedder(name).encode(
        texts,
        normalize_embeddings=True,
        convert_to_numpy=True,
        batch_size=16,
        show_progress_bar=len(texts) > 32,
    )
