"""NLU: Parse user intent from natural language using LangGraph agent."""

import logging
from uuid import uuid4

from smartflight.agent.agent import graph
from smartflight.config import settings
from smartflight.services.progress import ProgressCancelledError

logger = logging.getLogger(__name__)

def _resolve_session_id(session_id: str | None) -> str:
    return session_id or f"chat-{uuid4()}"


def _build_input_state(
    message: str,
    user_context: dict | None,
    session_id: str,
    progress_id: str | None,
    previous_state: dict | None = None,
) -> dict:
    """
    Build only the fresh per-turn input state.

    Previous graph state will be restored automatically by LangGraph
    via the checkpointer using thread_id.
    """
    previous_state = previous_state or {}
    return {
        "session_id": session_id,
        "progress_id": progress_id,
        "user_input": message,
        "user_context": user_context or {},
        "flight_query": previous_state.get("flight_query"),
        "clarification": previous_state.get("clarification"),
        "flight_preference": previous_state.get("flight_preference"),
        "alert_request": None,
        "flight_warning": None,
        "error_message": None,
        "flight_choices": None,
    }


def _get_previous_state(session_id: str) -> dict:
    snapshot = graph.get_state({"configurable": {"thread_id": session_id}})
    values = getattr(snapshot, "values", None)
    return values if isinstance(values, dict) else {}


def _safe_get_previous_state(session_id: str) -> dict:
    try:
        previous_state = _get_previous_state(session_id)
        logger.info(
            "Previous chat state found" if previous_state else "Previous chat state missing",
            extra={"session_id": session_id},
        )
        return previous_state
    except Exception:
        logger.warning(
            "Previous chat state lookup failed",
            extra={"session_id": session_id},
            exc_info=True,
        )
        return {}


def run_flight_search(
    message: str,
    user_context: dict | None = None,
    session_id: str | None = None,
    progress_id: str | None = None,
) -> dict:
    """
    Run the full flight agent pipeline and return the graph state.
    """
    resolved_session_id = _resolve_session_id(session_id)
    previous_state = _safe_get_previous_state(resolved_session_id)
    input_state = _build_input_state(
        message,
        user_context,
        resolved_session_id,
        progress_id,
        previous_state,
    )

    try:
        if not settings.llm_enabled:
            return {"error_message":"当前没有可用的语义模型，本轮未发起查询。请配置模型后重试。",
                    "flight_query":None,"flight_choices":[],"alert_request":None,"clarification":None}

        logger.info("LLM extraction started", extra={"session_id": resolved_session_id})
        thread_config = {"configurable": {"thread_id": resolved_session_id}}
        from . import trace
        with trace.call("LangGraph", "graph.invoke", {"user_input":message,"user_context":user_context}) as out:
            result = graph.invoke(input_state, config=thread_config)
            out.update(query=result.get("flight_query"),preferences=result.get("flight_preference"),
                       clarification=result.get("clarification"),results=len(result.get("flight_choices") or []))
        logger.info(
            "LLM extraction completed",
            extra={
                "session_id": resolved_session_id,
                "flights_count": len(result.get("flight_choices") or []),
            },
        )
        return result
    except ProgressCancelledError:
        raise
    except Exception as exc:
        logger.warning("Flight workflow unavailable: %s", type(exc).__name__)
        return {"flight_query": None, "flight_choices": [], "flight_preference": None,
                "clarification": None, "alert_request": None,
                "error_message": "航班流程未完成，无法核实本轮结果。请稍后重试。"}


def parse_flight_intent(message: str) -> dict:
    """
    Extract structured flight search parameters from user message using LLM.
    """
    result = run_flight_search(message)
    return {
        "flight_query": result.get("flight_query"),
        "clarification": result.get("clarification"),
        "flight_preference": result.get("flight_preference"),
        "error_message": result.get("error_message"),
    }
