"""The only place that talks to the embedding and language models.

Swap the model or host through the AI_* settings, or replace the two functions below.
"""

import json
import time

import httpx

from app.core.config import settings


class AiUnavailable(Exception):
    """The model service is down, slow to answer badly, or returned something unusable."""


class AiTimeout(AiUnavailable):
    """The answer did not arrive within the response limit."""


def new_deadline() -> float:
    return time.monotonic() + settings.ai_timeout_seconds


def _post(path: str, payload: dict, deadline: float) -> dict:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise AiTimeout("Response limit reached")
    try:
        response = httpx.post(settings.ai_base_url + path, json=payload, timeout=remaining)
        response.raise_for_status()
        return response.json()
    except httpx.TimeoutException as exc:
        raise AiTimeout("Response limit reached") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise AiUnavailable("Model service unavailable") from exc


def embed(texts: list[str], deadline: float | None = None) -> list[list[float]]:
    data = _post(
        "/api/embed",
        {"model": settings.ai_embedding_model, "input": texts, "keep_alive": settings.ai_keep_alive},
        new_deadline() if deadline is None else deadline,
    )
    vectors = data.get("embeddings") if isinstance(data, dict) else None
    if (
        not isinstance(vectors, list)
        or len(vectors) != len(texts)
        or any(not isinstance(v, list) or len(v) != settings.ai_embedding_dimensions for v in vectors)
    ):
        raise AiUnavailable("Unexpected embeddings")
    return vectors


def chat_json(messages: list[dict], schema: dict, deadline: float) -> dict:
    data = _post(
        "/api/chat",
        {
            "model": settings.ai_chat_model,
            "stream": False,
            "think": False,
            "keep_alive": settings.ai_keep_alive,
            "format": schema,
            "options": {"temperature": 0},
            "messages": messages,
        },
        deadline,
    )
    try:
        result = json.loads(data["message"]["content"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AiUnavailable("Unreadable model answer") from exc
    if not isinstance(result, dict):
        raise AiUnavailable("Unreadable model answer")
    return result
