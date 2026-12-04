"""Thin model adapter for Apertus.

All model calls in this repo go through this module. Configuration is read
from environment variables (loaded from `.env`); no keys live in code.

Three backends, selected with LLM_MODE:

- ``remote``: OpenAI-compatible `/chat/completions` endpoint at
  LLM_BASE_URL (e.g. CSCS via Keera), 70B or 8B.
- ``local``:  OpenAI-compatible local server (LM Studio, vLLM, llama.cpp) at
  LOCAL_BASE_URL with LOCAL_MODEL. Sovereignty proof: runs without cloud.
- ``mock``:   deterministic offline stand-in (see `core/mock.py`), so the demo
  and the tests run without any key or network.

If LLM_MODE is not set, ``remote`` is used when it is fully configured,
otherwise ``mock``.

`embed()` runs the local embedding model for retrieval (knowledge/), so that
model calls stay in this one module as well. No external API is used for it.

Fallback (remote only): if FALLBACK_BASE_URL, FALLBACK_API_KEY and FALLBACK_NAME are set,
a failed primary call (timeout after LLM_PRIMARY_TIMEOUT_S, connection error, HTTP error)
is sent once to the fallback endpoint, e.g. CSCS direct as primary and Keera as fallback.
After a failure the primary is skipped for FALLBACK_COOLDOWN_S seconds, so callers do not
wait for the same timeout on every question. `last_served()` tells which endpoint answered.

Empty values in .env (e.g. "LLM_TIMEOUT_S=") count as "not set".
"""

from __future__ import annotations

import logging
import os
import threading
import time
from functools import lru_cache
from typing import TYPE_CHECKING, Any

import requests
from dotenv import load_dotenv

if TYPE_CHECKING:
    import numpy as np

load_dotenv()

DEFAULT_TIMEOUT_S = 120
DEFAULT_PRIMARY_TIMEOUT_S = 30  # only with a fallback: give up on the primary after this
DEFAULT_COOLDOWN_S = 120
log = logging.getLogger(__name__)
_state = threading.local()  # which endpoint served the last call in this thread
_primary_down_until = 0.0
DEFAULT_EMBEDDING_MODEL = "BAAI/bge-m3"
# Local Apertus (MLX, LM Studio): thinking off, or the reasoning can use up
# max_tokens and leave no answer; tool calling also needs thinking off.
LOCAL_DEFAULTS: dict[str, Any] = {"chat_template_kwargs": {"enable_thinking": False}, "max_tokens": 1024}
MODES = ("remote", "local", "mock")


class ModelConfigError(RuntimeError):
    """Raised when required model settings are missing or invalid."""


def _remote_config(small: bool = False) -> tuple[str, str, str]:
    base_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "")
    model_var = "LLM_NAME_SMALL" if small else "LLM_NAME"
    model = os.getenv(model_var, "")
    missing = [
        name
        for name, value in (
            ("LLM_BASE_URL", base_url),
            ("LLM_API_KEY", api_key),
            (model_var, model),
        )
        if not value
    ]
    if missing:
        raise ModelConfigError(
            f"Missing settings in .env: {', '.join(missing)} (see .env.example)"
        )
    return base_url, api_key, model


def _local_config() -> tuple[str, str, str]:
    base_url = (os.getenv("LOCAL_BASE_URL") or "http://localhost:1234/v1").rstrip("/")
    model = os.getenv("LOCAL_MODEL", "")
    if not model:
        raise ModelConfigError("Missing LOCAL_MODEL in .env (see .env.example)")
    # Local servers usually ignore the key, but the header must be present.
    return base_url, os.getenv("LOCAL_API_KEY") or "local", model


def _fallback_config(small: bool = False) -> tuple[str, str, str] | None:
    """Fallback endpoint, or None if not fully configured (FALLBACK_NAME_SMALL defaults to FALLBACK_NAME)."""
    base_url = os.getenv("FALLBACK_BASE_URL", "").rstrip("/")
    api_key = os.getenv("FALLBACK_API_KEY", "")
    model = (os.getenv("FALLBACK_NAME_SMALL") if small else "") or os.getenv("FALLBACK_NAME", "")
    return (base_url, api_key, model) if base_url and api_key and model else None


def last_served() -> str:
    """'primary', 'fallback', 'local' or 'mock': the endpoint of the last chat() in this thread."""
    return getattr(_state, "served", "")


def _post(base_url: str, api_key: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    response = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]


def is_configured(small: bool = False) -> bool:
    """Return True if all settings for the remote model are present."""
    try:
        _remote_config(small)
        return True
    except ModelConfigError:
        return False


def mode() -> str:
    """Return the active backend: 'remote', 'local' or 'mock'."""
    chosen = os.getenv("LLM_MODE", "").strip().lower()
    if not chosen:
        return "remote" if is_configured() else "mock"
    if chosen not in MODES:
        raise ModelConfigError(f"LLM_MODE must be one of {MODES}, got {chosen!r}")
    return chosen


def model_name(small: bool = False) -> str:
    """Return the model identifier of the active backend (for logs and eval)."""
    active = mode()
    if active == "mock":
        return "mock"
    if active == "local":
        return _local_config()[2]
    return _remote_config(small)[2]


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
        small: Use LLM_NAME_SMALL (8B) instead of LLM_NAME (70B).
        **params: Extra request fields (e.g. temperature, max_tokens).

    Returns:
        The assistant message dict (keys like "content", "tool_calls").
    """
    global _primary_down_until
    active = mode()
    _state.served = active if active != "remote" else "primary"
    if active == "mock":
        from core import mock

        return mock.chat(messages, tools)

    if active == "local":
        base_url, api_key, model = _local_config()
        params = {**LOCAL_DEFAULTS, **params}
    else:
        base_url, api_key, model = _remote_config(small)

    payload: dict[str, Any] = {"model": model, "messages": messages, **params}
    if tools:
        payload["tools"] = tools
    timeout = float(os.getenv("LLM_TIMEOUT_S") or DEFAULT_TIMEOUT_S)

    fallback = _fallback_config(small) if active == "remote" else None
    if fallback is None:
        return _post(base_url, api_key, payload, timeout)

    if time.monotonic() >= _primary_down_until:
        try:
            return _post(base_url, api_key, payload,
                         min(timeout, float(os.getenv("LLM_PRIMARY_TIMEOUT_S") or DEFAULT_PRIMARY_TIMEOUT_S)))
        except (requests.RequestException, KeyError, ValueError) as exc:
            _primary_down_until = time.monotonic() + float(os.getenv("FALLBACK_COOLDOWN_S") or DEFAULT_COOLDOWN_S)
            log.warning("primary model endpoint failed (%s), using the fallback", type(exc).__name__)
    fb_url, fb_key, fb_model = fallback
    _state.served = "fallback"
    return _post(fb_url, fb_key, {**payload, "model": fb_model}, timeout)


# --- Frontier reference (evaluation only) -----------------------------------------
# Claude is the frontier model the CSS asked for as a benchmark (Tech-Bauplan T6). It is
# never used by the product: only eval.behaviour calls it, with synthetic text questions.
DEFAULT_FRONTIER_MODEL = "claude-opus-5-5"


def frontier_model_name() -> str:
    return os.getenv("BENCH_CLAUDE_MODEL") or DEFAULT_FRONTIER_MODEL


def frontier_configured() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def chat_frontier(messages: list[dict[str, Any]], *, max_tokens: int = 4096) -> dict[str, Any]:
    """Same call shape as chat() without tools, answered by Claude via the official SDK.

    OpenAI-style system messages become the top-level `system` field. Thinking is always on
    for Claude Opus 5.5; its depth is set with BENCH_CLAUDE_EFFORT (low | medium | high,
    default medium, the model's own default) and counts as output tokens. Returns
    {"content": text, "usage": {"input_tokens", "output_tokens"}, "model": id}.
    """
    import anthropic  # eval-only dependency, see requirements.txt

    if not frontier_configured():
        raise RuntimeError("ANTHROPIC_API_KEY is not set in .env")
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    turns = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
    client = anthropic.Anthropic(timeout=float(os.getenv("LLM_TIMEOUT_S") or DEFAULT_TIMEOUT_S))
    request: dict[str, Any] = {"model": frontier_model_name(), "max_tokens": max_tokens, "messages": turns,
                               "output_config": {"effort": os.getenv("BENCH_CLAUDE_EFFORT") or "medium"}}
    if system:
        request["system"] = system
    response = client.messages.create(**request)
    text = "".join(block.text for block in response.content if block.type == "text")
    return {"content": text, "model": response.model,
            "usage": {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}}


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
