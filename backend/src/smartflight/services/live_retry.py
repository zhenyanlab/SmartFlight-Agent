"""Retry a single read-only provider operation, never an entire conversation."""
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Callable, TypeVar

import httpx

from . import trace
from .progress import emit_activity, raise_if_progress_cancelled

T = TypeVar("T")
MAX_RETRIES = 3


def transient(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (408, 425, 429, 500, 502, 503, 504)
    return isinstance(exc, (httpx.TransportError, TimeoutError, ConnectionError))


def delay(exc: Exception, attempt: int) -> float:
    fallback = 2 ** attempt
    if not isinstance(exc, httpx.HTTPStatusError):
        return fallback
    value = exc.response.headers.get("Retry-After", "")
    if value.isdigit():
        return max(fallback, int(value))
    try:
        return max(fallback, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return fallback


def lookup(name: str, operation: Callable[[], T], *,
           retryable: Callable[[Exception], bool] = transient) -> T:
    pid = trace.progress_id()
    for attempt in range(MAX_RETRIES + 1):
        raise_if_progress_cancelled(pid)
        try:
            result = operation()
        except Exception as exc:
            if not retryable(exc):
                raise
            if attempt == MAX_RETRIES:
                emit_activity(pid, f"{name}已自动重试 {MAX_RETRIES} 次，仍未完成", status="error")
                raise
            seconds = delay(exc, attempt)
            if seconds > 60:
                emit_activity(pid, f"{name}要求等待超过一分钟，本轮停止重试", status="warn")
                raise
            emit_activity(pid, f"{name}暂时失败，{seconds:.0f} 秒后由服务端重试 {attempt+1}/{MAX_RETRIES}",
                          status="warn")
            until = time.monotonic() + seconds
            while (remaining := until - time.monotonic()) > 0:
                raise_if_progress_cancelled(pid)
                time.sleep(min(remaining, 0.25))
        else:
            if attempt:
                emit_activity(pid, f"{name}第 {attempt} 次重试已收到有效响应", status="ok")
            return result
    raise AssertionError("unreachable")
