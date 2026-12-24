from __future__ import annotations

import asyncio
import email.utils
import logging
import random
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any, TypeVar

import httpx

from app.agent.errors import GenieError


logger = logging.getLogger(__name__)
T = TypeVar("T")


def _status_code(error: Exception) -> int | None:
    for value in (
        getattr(error, "status_code", None),
        getattr(error, "code", None),
        getattr(getattr(error, "response", None), "status_code", None),
    ):
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            continue
        if 100 <= parsed <= 599:
            return parsed
    return None


def _retry_after_seconds(error: Exception, now: float) -> float | None:
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    retry_after = headers.get("Retry-After") or headers.get("retry-after")
    if retry_after is None:
        return None
    try:
        return max(0.0, float(retry_after))
    except (TypeError, ValueError):
        try:
            retry_at = email.utils.parsedate_to_datetime(str(retry_after))
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0.0, retry_at.timestamp() - now)


def _is_timeout(error: Exception) -> bool:
    return isinstance(error, (TimeoutError, httpx.TimeoutException))


def _is_network_error(error: Exception) -> bool:
    return isinstance(
        error,
        (
            httpx.NetworkError,
            httpx.ProtocolError,
            ConnectionError,
            OSError,
        ),
    )


def _is_transient(error: Exception) -> bool:
    if _is_timeout(error) or _is_network_error(error):
        return True
    return _status_code(error) in {429, 500, 502, 503, 504}


def _provider_error(error: Exception) -> GenieError:
    if _is_timeout(error):
        return GenieError(
            "MODEL_TIMEOUT",
            "The Gemini request timed out. Please try again.",
            504,
        )
    status = _status_code(error)
    if status == 429:
        return GenieError(
            "MODEL_RATE_LIMITED",
            "Gemini is rate limiting requests. Please try again shortly.",
            429,
        )
    if status in {500, 502, 503, 504} or _is_network_error(error):
        return GenieError(
            "MODEL_PROVIDER_UNAVAILABLE",
            "Gemini is temporarily unavailable. Please try again shortly.",
            503,
        )
    if status in {401, 403}:
        return GenieError(
            "MODEL_AUTH_FAILED",
            "Gemini authentication failed. Check the local API key configuration.",
            502,
        )
    if status in {400, 422}:
        return GenieError(
            "MODEL_REQUEST_INVALID",
            "Gemini rejected the request. Please try a different request.",
            502,
        )
    return GenieError(
        "MODEL_PROVIDER_ERROR",
        "Gemini could not process this request.",
        502,
    )


async def invoke_with_retries(
    operation: Callable[[], Awaitable[T]],
    *,
    retry_limit: int,
    base_delay: float,
    max_delay: float,
    attempt_timeout: float,
    deadline: float,
    correlation_id: str,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    uniform: Callable[[float, float], float] = random.uniform,
    clock: Callable[[], float] = time.monotonic,
    wall_clock: Callable[[], float] = time.time,
) -> T:
    """Retry only a transient Gemini generation request within its request deadline."""
    last_error: Exception | None = None

    for attempt in range(retry_limit + 1):
        remaining = deadline - clock()
        if remaining <= 0:
            raise GenieError(
                "MODEL_TIMEOUT",
                "The Genie request exceeded its time limit. Please try again.",
                504,
            ) from last_error
        try:
            return await asyncio.wait_for(
                operation(),
                timeout=min(attempt_timeout, remaining),
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            last_error = exc
            if not _is_transient(exc) or attempt >= retry_limit:
                raise _provider_error(exc) from exc

            status = _status_code(exc)
            backoff_cap = min(max_delay, base_delay * (2**attempt))
            delay = uniform(0.0, backoff_cap) if backoff_cap else 0.0
            retry_after = _retry_after_seconds(exc, wall_clock())
            if retry_after is not None:
                delay = max(delay, retry_after)
            remaining = deadline - clock()
            if delay >= remaining:
                raise _provider_error(exc) from exc

            logger.warning(
                "Retrying Gemini generation; correlation_id=%s attempt=%s "
                "status=%s exception_type=%s delay_seconds=%.3f",
                correlation_id,
                attempt + 1,
                status,
                type(exc).__name__,
                delay,
            )
            await sleep(delay)

    raise _provider_error(last_error or RuntimeError("Gemini request failed"))
