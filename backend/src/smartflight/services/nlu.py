"""Flight tool for the travel agent. Keep recent requests and conditions separate from provider results."""
from collections import OrderedDict
from copy import deepcopy
import logging
from threading import Lock
from uuid import uuid4

from smartflight.agent.extract_preference import extract_preference_node
from smartflight.agent.extract_query import extract_query_node
from smartflight.agent.filter_flights import filter_flights_node
from smartflight.agent.search_flights import search_flights_node
from smartflight.config import settings
from smartflight.services import trace, persistence
from smartflight.services.progress import ProgressCancelledError

logger = logging.getLogger(__name__)
_history = OrderedDict()
_lock = Lock()


def _remember(session_id, state):
    fields = ("user_input", "flight_query", "clarification", "flight_preference")
    turn = deepcopy({key: state.get(key) for key in fields})
    persistence.state_put(session_id, 'flights', [*state['history'], turn][-5:])


def _extract_conditions(state):
    query = trace.node("extract_query", extract_query_node)(state)
    preferences = trace.node("extract_preference", extract_preference_node)(state)
    state.update(query)
    state.update(preferences)


def run_flight_search(message, user_context=None, session_id=None, progress_id=None, *, alternate=None, parameters=None):
    if not settings.llm_enabled:
        return {"error_message": "当前没有可用的语义模型，本轮未发起查询。请配置模型后重试。",
                "flight_query": None, "flight_choices": [], "alert_request": None, "clarification": None}

    session_id = session_id or f"chat-{uuid4()}"
    context = user_context or {}
    history = persistence.state_get(session_id, 'flights', []) if alternate is None and context.get('same_trip', True) else []
    previous = history[-1] if history else {}
    state = dict(session_id=session_id, progress_id=progress_id, user_input=message,
                 user_context=context, history=history, flight_query=previous.get("flight_query"),
                 clarification=previous.get("clarification"), flight_preference=previous.get("flight_preference"),
                 alert_request=None, flight_warning=None, error_message=None, flight_choices=None)
    name = "flight.search" if alternate is None else "flight.alternate"
    args = parameters if parameters is not None else dict(user_input=message, user_context=context) if alternate is None else alternate
    try:
        with trace.call("Python", name, args) as out:
            if parameters is not None:
                # Reuse the calling model's typed arguments; no second semantic extraction.
                state.update(parameters, clarification=None)
                _remember(session_id, state)
            elif alternate is None:
                _extract_conditions(state)
                _remember(session_id, state)
            else:
                # A substitute airport applies only to this lookup.
                state.update(alternate, alternate_lookup=True)
            clarification = state.get("clarification") or {}
            alert = state.get("alert_request") or {}
            if (not state.get("error_message") and state.get("flight_query")
                    and clarification.get("can_search", True)
                    and alert.get("intent") not in ("cancel", "clarify")):
                state.update(trace.node("search_flights", search_flights_node)(state))
                if not state.get("error_message"):
                    state.update(trace.node("filter_flights", filter_flights_node)(state))
            out.update(query=state.get("flight_query"), preferences=state.get("flight_preference"),
                       clarification=clarification, results=len(state.get("flight_choices") or []),
                       error=state.get("error_message"))
        return state
    except ProgressCancelledError:
        raise
    except Exception as exc:
        logger.warning("Flight tool failed: %s", type(exc).__name__)
        return {"flight_query": None, "flight_choices": [], "flight_preference": None,
                "clarification": None, "alert_request": None,
                "error_message": "航班查询未完成，无法核实本轮结果。请稍后重试。"}
