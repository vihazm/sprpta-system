"""The only place that talks to the embedding model.

Swap the model or host through the AI_* settings, or replace the function below. Every request is noted in
ai_calls (how it ended and how long it took, never its text) for the System health page.
"""

import json
import logging
import time

import httpx

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import AiCall

log = logging.getLogger(__name__)


class AiUnavailable(Exception):
    """The model service is down, slow to answer badly, or returned something unusable."""


class AiTimeout(AiUnavailable):
    """The answer did not arrive within the response limit."""


def new_deadline() -> float:
    return time.monotonic() + settings.ai_timeout_seconds


def _note(kind: str, outcome: str, started: float) -> None:
    """Record one request in its own short transaction. Failing to record never fails the request."""
    try:
        with SessionLocal() as db:
            db.add(AiCall(kind=kind, outcome=outcome, duration_ms=int((time.monotonic() - started) * 1000)))
            db.commit()
    except Exception:
        log.warning("The AI request could not be recorded.", exc_info=True)


def _post(path: str, payload: dict, deadline: float) -> dict:
    kind, started, outcome = path.rsplit("/", 1)[-1], time.monotonic(), "failed"
    try:
        data = _send(path, payload, deadline)
        outcome = "ok"
        return data
    except AiTimeout:
        outcome = "timeout"
        raise
    finally:
        _note(kind, outcome, started)


def _send(path: str, payload: dict, deadline: float) -> dict:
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
