"""Retain search criteria only. Recheck the exact displayed offer on every click."""
import hashlib
import json
from collections import OrderedDict
from threading import Lock
from typing import TypedDict

from fastapi import HTTPException
from smartflight.agent.filter_flights import fetch_booking_url_for_choice
from smartflight.agent.search_flights import search_one_way, search_round_trip


class LatestIntentRecord(TypedDict):
    flight_query: dict
    flight_preference: dict


_result_sets_lock = Lock()
_latest_intent_by_session: dict[str, LatestIntentRecord] = {}
_queries = OrderedDict()


def remember_query(session_id, request_id, query):
    with _result_sets_lock:
        _queries[session_id, request_id] = dict(query)
        if len(_queries) > 512:
            _queries.popitem(last=False)


def offer_id(choice):
    # Ignore volatile provider tokens and ordering. Never silently substitute another fare.
    keys = ("trip", "from_airport", "to_airport", "departure_date", "return_date",
            "flights", "flights_2", "price", "price_2", "currency")
    identity = json.dumps([choice.get(k) for k in keys], sort_keys=True, default=str)
    return "offer-" + hashlib.sha256(identity.encode()).hexdigest()


def remember_latest_intent(
    session_id: str,
    flight_query: dict,
    flight_preference: dict | None = None,
) -> None:
    if not flight_query:
        return
    with _result_sets_lock:
        _latest_intent_by_session[session_id] = {
            "flight_query": dict(flight_query or {}),
            "flight_preference": dict(flight_preference or {}),
        }


def get_latest_intent(session_id: str) -> LatestIntentRecord | None:
    with _result_sets_lock:
        record = _latest_intent_by_session.get(session_id)
        if record is None:
            return None
        return {
            "flight_query": dict(record["flight_query"]),
            "flight_preference": dict(record["flight_preference"]),
        }


def resolve_booking_url(session_id: str, result_set_id: str, flight_id: str) -> str:
    with _result_sets_lock:
        query = _queries.get((session_id, result_set_id))
    if not query:
        raise HTTPException(404, "查询条件已失效，请重新搜索。")
    search = search_round_trip if query.get("trip") == "round_trip" else search_one_way
    try:
        choices = search(query)
        choice = next((c for c in choices if offer_id(c) == flight_id), None)
        url = fetch_booking_url_for_choice(choice, query) if choice else None
    except Exception as exc:
        raise HTTPException(502, "实时核价失败，请稍后重试。") from exc
    if not choice:
        raise HTTPException(409, "原航班或价格已变动，请重新搜索。")
    if not url:
        raise HTTPException(502, "没有可用的预订链接。")
    return url
