"""Thin model adapter for Apertus.

All model calls in this repo go through this module. Configuration is read
from environment variables (loaded from `.env`); no keys live in code.

Three backends, selected with APERTUS_MODE:

- ``remote``: OpenAI-compatible `/chat/completions` endpoint at
  APERTUS_BASE_URL (e.g. CSCS via Keera), 70B or 8B.
- ``local``:  OpenAI-compatible local server (LM Studio, vLLM, llama.cpp) at
  LOCAL_BASE_URL with LOCAL_MODEL. Sovereignty proof: runs without cloud.
- ``mock``:   deterministic offline stand-in (see `core/mock.py`), so the demo
  and the tests run without any key or network.

If APERTUS_MODE is not set, ``remote`` is used when it is fully configured,
otherwise ``mock``.
"""

from __future__ import annotations

import os
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

DEFAULT_TIMEOUT_S = 120
MODES = ("remote", "local", "mock")


class ModelConfigError(RuntimeError):
    """Raised when required model settings are missing or invalid."""


def _remote_config(small: bool = False) -> tuple[str, str, str]:
    base_url = os.getenv("APERTUS_BASE_URL", "").rstrip("/")
    api_key = os.getenv("APERTUS_API_KEY", "")
    model_var = "APERTUS_MODEL_SMALL" if small else "APERTUS_MODEL"
    model = os.getenv(model_var, "")
    missing = [
        name
        for name, value in (
            ("APERTUS_BASE_URL", base_url),
            ("APERTUS_API_KEY", api_key),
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
    base_url = os.getenv("LOCAL_BASE_URL", "http://localhost:1234/v1").rstrip("/")
    model = os.getenv("LOCAL_MODEL", "")
    if not model:
        raise ModelConfigError("Missing LOCAL_MODEL in .env (see .env.example)")
    # Local servers usually ignore the key, but the header must be present.
    return base_url, os.getenv("LOCAL_API_KEY", "local"), model


def is_configured(small: bool = False) -> bool:
    """Return True if all settings for the remote model are present."""
    try:
        _remote_config(small)
        return True
    except ModelConfigError:
        return False


def mode() -> str:
    """Return the active backend: 'remote', 'local' or 'mock'."""
    chosen = os.getenv("APERTUS_MODE", "").strip().lower()
    if not chosen:
        return "remote" if is_configured() else "mock"
    if chosen not in MODES:
        raise ModelConfigError(f"APERTUS_MODE must be one of {MODES}, got {chosen!r}")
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
        small: Use APERTUS_MODEL_SMALL (8B) instead of APERTUS_MODEL (70B).
        **params: Extra request fields (e.g. temperature, max_tokens).

    Returns:
        The assistant message dict (keys like "content", "tool_calls").
    """
    active = mode()
    if active == "mock":
        from core import mock

        return mock.chat(messages, tools)

    if active == "local":
        base_url, api_key, model = _local_config()
    else:
        base_url, api_key, model = _remote_config(small)

    payload: dict[str, Any] = {"model": model, "messages": messages, **params}
    if tools:
        payload["tools"] = tools

    response = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json=payload,
        timeout=DEFAULT_TIMEOUT_S,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]
