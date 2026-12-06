from __future__ import annotations

import logging
import os

from smartflight.agent.state import AgentState, FlightInformation, FlightPreference, FlightQuery
from smartflight.services.flights_mcp import FlightsMcpError, resolve_booking_urls
from smartflight.services.progress import emit_progress

logger = logging.getLogger(__name__)

BOOKING_URL_FETCH_TIMEOUT_MS = int(os.getenv("SMARTFLIGHT_BOOKING_URL_FETCH_TIMEOUT_MS", "45000"))
BOOKING_URL_FETCH_MAX_ATTEMPTS = 2
DEFAULT_LANGUAGE = "en-US"
DEFAULT_CURRENCY = "SGD"


def _build_booking_itinerary(choice: FlightInformation) -> dict | None:
    if choice["trip"] == "round_trip":
        itinerary = choice.get("selected_itinerary")
        return dict(itinerary) if isinstance(itinerary, dict) else itinerary

    selected_leg = choice.get("selected_leg")
    if not selected_leg:
        return None
    return {"legs": [selected_leg]}


def _build_booking_legs(choice: FlightInformation) -> list[dict[str, str]]:
    legs = [
        {
            "date": choice["departure_date"],
            "origin_airport": choice["from_airport"],
            "destination_airport": choice["to_airport"],
        }
    ]
    if choice["trip"] == "round_trip" and choice.get("return_date"):
        legs.append(
            {
                "date": choice["return_date"],
                "origin_airport": choice["to_airport"],
                "destination_airport": choice["from_airport"],
            }
        )
    return legs


def _to_mcp_trip_type(trip: str) -> str:
    return "round-trip" if trip == "round_trip" else "one-way"


def _to_mcp_passengers(passengers: int) -> dict[str, int]:
    return {
        "adults": max(1, int(passengers)),
        "children": 0,
        "infants_in_seat": 0,
        "infants_on_lap": 0,
    }


def fetch_booking_url_for_choice(choice: FlightInformation, flight_query: FlightQuery) -> str | None:
    if choice.get("booking_url"):
        return choice["booking_url"]
    itinerary = _build_booking_itinerary(choice)
    if not itinerary:
        return None

    booking_urls: list[str] = []
    for attempt in range(1, BOOKING_URL_FETCH_MAX_ATTEMPTS + 1):
        try:
            booking_urls = resolve_booking_urls(
                itinerary=itinerary,
                legs=_build_booking_legs(choice),
                trip_type=_to_mcp_trip_type(choice["trip"]),
                passengers=_to_mcp_passengers(flight_query["passengers"]),
                seat=flight_query["seat_classes"],
                language=DEFAULT_LANGUAGE,
                currency=DEFAULT_CURRENCY,
                timeout_seconds=max(1, BOOKING_URL_FETCH_TIMEOUT_MS // 1000),
            )
            break
        except FlightsMcpError as exc:
            logger.warning(
                "Booking URL fetch attempt failed",
                extra={
                    "from_airport": choice["from_airport"],
                    "to_airport": choice["to_airport"],
                    "trip": choice["trip"],
                    "retry_attempt": attempt,
                    "operation": "resolve_booking_urls",
                    "error_code": exc.code,
                    "retryable": exc.retryable,
                    "error_message": str(exc),
                },
            )
            if attempt == BOOKING_URL_FETCH_MAX_ATTEMPTS:
                return None
    if not booking_urls:
        logger.warning(
            "Booking URL fetch returned no URLs",
            extra={
                "from_airport": choice["from_airport"],
                "to_airport": choice["to_airport"],
                "trip": choice["trip"],
                "operation": "resolve_booking_urls",
            },
        )
        return None
    return booking_urls[0]


def _get_total_price(choice: FlightInformation) -> float:
    if choice["trip"] == "one_way":
        return float(choice["price"])
    return float(choice["price"]) + float(choice["price_2"] or 0.0)


def _get_total_duration(choice: FlightInformation) -> int:
    if choice["trip"] == "one_way":
        return int(choice["duration"])
    return int(choice["duration"]) + int(choice["duration_2"] or 0)


def _is_direct_effective(choice: FlightInformation) -> bool:
    if choice["trip"] == "one_way":
        return bool(choice["is_direct"])
    return bool(choice["is_direct"]) and bool(choice["is_direct_2"])


def _leg_stop_count(segments) -> int:
    if not segments:
        return 0
    return max(0, len(segments) - 1)


def _effective_stop_bounds(choice: FlightInformation) -> tuple[int, int]:
    outbound_stops = _leg_stop_count(choice.get("flights") or [])
    if choice["trip"] == "one_way":
        return outbound_stops, outbound_stops
    inbound_stops = _leg_stop_count(choice.get("flights_2") or [])
    return min(outbound_stops, inbound_stops), max(outbound_stops, inbound_stops)


def _all_airlines(choice: FlightInformation) -> list[str]:
    return list(choice.get("airlines") or []) + list(choice.get("airlines_2") or [])


def _matches_preferences(choice: FlightInformation, pref: FlightPreference) -> bool:
    total_price = _get_total_price(choice)
    total_duration = _get_total_duration(choice)
    effective_min_stops, effective_max_stops = _effective_stop_bounds(choice)

    if pref.get("direct_only") is True and not _is_direct_effective(choice):
        return False
    if pref.get("max_stops") is not None and effective_max_stops > pref["max_stops"]:
        return False
    if pref.get("min_stops") is not None and effective_min_stops < pref["min_stops"]:
        return False
    if pref.get("max_price") is not None and total_price > pref["max_price"]:
        return False
    if pref.get("min_price") is not None and total_price < pref["min_price"]:
        return False
    if pref.get("max_duration") is not None and total_duration > pref["max_duration"]:
        return False
    if pref.get("min_duration") is not None and total_duration < pref["min_duration"]:
        return False
    return True


def _compute_rank_score(
    choice: FlightInformation,
    pref: FlightPreference,
    price_min: float,
    price_max: float,
    duration_min: int,
    duration_max: int,
) -> float:
    total_price = _get_total_price(choice)
    total_duration = _get_total_duration(choice)
    is_direct = _is_direct_effective(choice)

    preferred_airlines = pref.get("preferred_airlines") or []
    airline_match = 0
    if preferred_airlines:
        choice_airlines = set(_all_airlines(choice))
        if any(airline in choice_airlines for airline in preferred_airlines):
            airline_match = 1

    price_norm = 0.0 if price_max == price_min else (total_price - price_min) / (price_max - price_min)
    duration_norm = (
        0.0 if duration_max == duration_min else (total_duration - duration_min) / (duration_max - duration_min)
    )
    direct_penalty = 0.0 if is_direct else 0.15
    airline_penalty = 0.0 if airline_match else (0.08 if preferred_airlines else 0.0)
    return 0.55 * price_norm + 0.30 * duration_norm + direct_penalty + airline_penalty


def _keep_best_option_per_destination(choices: list[FlightInformation]) -> list[FlightInformation]:
    best_by_destination: dict[str, FlightInformation] = {}
    for choice in choices:
        best_by_destination.setdefault(choice["to_airport"], choice)
    return list(best_by_destination.values())


def filter_flights_node(state: AgentState) -> AgentState:
    flight_choices = state.get("flight_choices")
    flight_preference = state.get("flight_preference") or {}
    flight_query = state.get("flight_query") or {}
    progress_id = state.get("progress_id")
    is_multi_destination = flight_query.get("is_multi_destination", False)

    if not flight_choices:
        logger.info(
            "No flight choices to filter",
            extra={"choices_count": 0, "filtered_count": 0},
        )
        return {
            "flight_choices": [],
            "error_message": state.get("error_message"),
        }

    try:
        emit_progress(progress_id, "ranking_results", "Ranking and filtering flight results...")
        logger.info(
            "Filtering flight choices started",
            extra={
                "choices_count": len(flight_choices),
                "trip": flight_query.get("trip"),
            },
        )

        filtered_choices = [
            choice for choice in flight_choices if _matches_preferences(choice, flight_preference)
        ]
        if not filtered_choices:
            logger.warning(
                "No matching flights after preference filters",
                extra={
                    "choices_count": len(flight_choices),
                    "filtered_count": 0,
                    "trip": flight_query.get("trip"),
                },
            )
            return {"flight_choices": [], "error_message": None}

        prices = [_get_total_price(choice) for choice in filtered_choices]
        durations = [_get_total_duration(choice) for choice in filtered_choices]
        price_min = min(prices) if prices else 0.0
        price_max = max(prices) if prices else 0.0
        duration_min = min(durations) if durations else 0
        duration_max = max(durations) if durations else 0

        def sort_key(choice: FlightInformation):
            score = _compute_rank_score(
                choice=choice,
                pref=flight_preference,
                price_min=price_min,
                price_max=price_max,
                duration_min=duration_min,
                duration_max=duration_max,
            )
            return (
                score,
                _get_total_price(choice),
                _get_total_duration(choice),
                0 if _is_direct_effective(choice) else 1,
            )

        sorted_choices = sorted(filtered_choices, key=sort_key)
        if is_multi_destination:
            sorted_choices = _keep_best_option_per_destination(sorted_choices)

        result = {
            **state,
            "flight_choices": sorted_choices,
            "error_message": None,
        }

        logger.debug("=== flight_query ===")
        for key, value in (result.get("flight_query") or {}).items():
            logger.debug("  %s: %s", key, value)

        logger.debug("\n=== flight_preference ===")
        for key, value in (result.get("flight_preference") or {}).items():
            logger.debug("  %s: %s", key, value)

        logger.info(
            "Filtering flight choices completed",
            extra={
                "choices_count": len(flight_choices),
                "filtered_count": len(sorted_choices),
                "trip": flight_query.get("trip"),
            },
        )
        return result
    except Exception as exc:
        return {
            "error_message": f"Flight filtering failed: {exc}",
        }
