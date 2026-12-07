"""In-memory progress event bus for streaming chat updates."""

from __future__ import annotations

from dataclasses import dataclass, field
from queue import Queue
from threading import Event, Lock
from typing import Any


class ProgressCancelledError(RuntimeError):
    """Raised when a request-scoped progress channel has been cancelled."""


@dataclass
class ProgressSession:
    queue: Queue[dict[str, Any]] = field(default_factory=Queue)
    cancelled: Event = field(default_factory=Event)
    sink: Any = None

    def publish(self, event):
        if self.sink:
            self.sink(event)
        else:
            self.queue.put(event)


_progress_sessions: dict[str, ProgressSession] = {}
_lock = Lock()


def register_progress_queue(session_id: str, sink=None) -> Queue[dict[str, Any]]:
    session = ProgressSession(sink=sink)
    with _lock:
        _progress_sessions[session_id] = session
    return session.queue


def unregister_progress_queue(session_id: str) -> None:
    with _lock:
        _progress_sessions.pop(session_id, None)


def cancel_progress(session_id: str | None) -> None:
    if not session_id:
        return

    with _lock:
        session = _progress_sessions.get(session_id)

    if session is not None:
        session.cancelled.set()


def is_progress_cancelled(session_id: str | None) -> bool:
    if not session_id:
        return False

    with _lock:
        session = _progress_sessions.get(session_id)

    return bool(session and session.cancelled.is_set())


def raise_if_progress_cancelled(session_id: str | None) -> None:
    if is_progress_cancelled(session_id):
        raise ProgressCancelledError("Progress stream was cancelled.")


def emit_progress(session_id: str | None, stage: str, message: str) -> None:
    if not session_id:
        return

    with _lock:
        session = _progress_sessions.get(session_id)

    if session is None or session.cancelled.is_set():
        return

    session.publish(
        {
            "type": "progress",
            "stage": stage,
            "message": message,
        }
    )


def emit_completed(session_id: str | None, data: dict[str, Any]) -> None:
    if not session_id:
        return

    with _lock:
        session = _progress_sessions.get(session_id)

    if session is None or session.cancelled.is_set():
        return

    session.publish(
        {
            "type": "completed",
            "data": data,
        }
    )


def emit_error(session_id: str | None, message: str) -> None:
    if not session_id:
        return

    with _lock:
        session = _progress_sessions.get(session_id)

    if session is None or session.cancelled.is_set():
        return

    session.publish(
        {
            "type": "error",
            "message": message,
        }
    )


def emit_activity(session_id: str | None, message: str, *, status: str = "info",
                  summary: str = "", detail: dict | None = None) -> None:
    """Send only public task facts, never model internals or raw provider payloads."""
    if not session_id:
        return
    with _lock:
        session = _progress_sessions.get(session_id)
    if session and not session.cancelled.is_set():
        event = dict(type="activity", message=message, status=status, summary=summary)
        if detail is not None:
            event["detail"] = detail
        session.publish(event)
