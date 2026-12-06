"""Thin MCP client for the local flights-search stdio server."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import timedelta
import logging
import os
from time import perf_counter
from typing import Any

import anyio
import httpx
from . import simulation
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from smartflight.config import settings
from . import trace, live_retry

DEFAULT_TOOL_TIMEOUT_SECONDS = 60

# Each invocation owns its counters. Worker threads inherit the same lists via copy_context.
_evidence = ContextVar("flight_evidence", default=None)


@contextmanager
def flight_evidence():
    counts = {"attempts": [], "successes": [], "errors": []}
    token = _evidence.set(counts)
    try:
        yield counts
    finally:
        _evidence.reset(token)


logger = logging.getLogger(__name__)


@dataclass
class FlightsMcpError(Exception):
    message: str
    code: str = "mcp_runtime_error"
    retryable: bool = False
    remediation: str | None = None

    def __str__(self) -> str:
        return self.message


def _server_environment() -> dict[str, str]:
    env = os.environ.copy()
    for secret in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "SMTP_PASSWORD"):
        env.pop(secret, None)
    src_path = str(settings.FLIGHTS_SEARCH_SRC)
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        src_path if not existing else os.pathsep.join([src_path, existing])
    )
    return env


def _server_parameters() -> StdioServerParameters:
    return StdioServerParameters(
        command=settings.FLIGHTS_SEARCH_SERVER_PYTHON,
        args=["-m", settings.FLIGHTS_SEARCH_SERVER_MODULE],
        env=_server_environment(),
        cwd=settings.FLIGHTS_SEARCH_REPO,
    )


def _ensure_server_repo_exists() -> None:
    if not settings.FLIGHTS_SEARCH_REPO.exists():
        raise FlightsMcpError(
            message=(
                "Flights MCP server repository was not found at "
                f"{settings.FLIGHTS_SEARCH_REPO}."
            ),
            code="mcp_server_missing",
            remediation="Restore flights-search or update FLIGHTS_SEARCH_REPO.",
        )
    if not settings.FLIGHTS_SEARCH_SRC.exists():
        raise FlightsMcpError(
            message=(
                "Flights MCP server source directory was not found at "
                f"{settings.FLIGHTS_SEARCH_SRC}."
            ),
            code="mcp_server_missing",
            remediation="Restore flights-search/src or update FLIGHTS_SEARCH_REPO.",
        )


def _extract_tool_payload(result) -> dict[str, Any]:
    if getattr(result, "structuredContent", None):
        return dict(result.structuredContent)
    if getattr(result, "content", None):
        for item in result.content:
            text = getattr(item, "text", None)
            if isinstance(text, str) and text.strip().startswith("{"):
                import json

                return json.loads(text)
    return {}


def _raise_tool_error(result) -> None:
    payload = _extract_tool_payload(result)
    message = payload.get("message") or "Flights MCP tool call failed."
    raise FlightsMcpError(
        message=message,
        code=payload.get("code") or "mcp_tool_error",
        retryable=bool(payload.get("retryable")),
        remediation=payload.get("remediation"),
    )


async def _call_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    timeout_seconds: int = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    _ensure_server_repo_exists()
    server = _server_parameters()

    try:
        async with stdio_client(server) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                if trace.need_discovery():
                    try:
                        with trace.call("MCP", "tools/list", {}) as info:
                            listed = await session.list_tools()
                            info["tools"] = [dict(name=t.name,inputSchema=t.inputSchema) for t in listed.tools]
                    except Exception:
                        logger.warning("Optional MCP discovery failed")
                result = await session.call_tool(
                    name,
                    arguments=arguments,
                    read_timeout_seconds=timedelta(seconds=timeout_seconds),
                )
    except FlightsMcpError:
        raise
    except Exception as exc:
        raise FlightsMcpError(
            message=f"Flights MCP server call failed for {name}: {exc}",
            code="mcp_runtime_error",
        ) from exc

    if getattr(result, "isError", False):
        _raise_tool_error(result)

    return _extract_tool_payload(result)


def call_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    timeout_seconds: int = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    started_at = perf_counter()
    async def runner() -> dict[str, Any]:
        return await _call_tool(
            name,
            arguments,
            timeout_seconds=timeout_seconds,
        )

    try:
        if "legs" in arguments:
            with trace.call("参数", "航段 → " + name, {
                "route":[[leg.get("origin_airport"),leg.get("destination_airport"),leg.get("date")]
                         for leg in arguments["legs"]],
                "trip_type":arguments.get("trip_type"),"passengers":arguments.get("passengers")
            }) as assembled:
                assembled["arguments"]=arguments
        search = name in {"search_flights", "search_return_flights"}

        def invoke():
            provider = "HTTP" if simulation.scenario else "MCP"
            label = "模拟 " + name if simulation.scenario else name
            with trace.call(provider, label, arguments) as out:
                evidence = _evidence.get() if search else None
                if evidence is not None:
                    evidence["attempts"].append(name)
                try:
                    if simulation.scenario and search:
                        try:
                            result = simulation.request("/flights", arguments)
                        except httpx.HTTPError as exc:
                            raise FlightsMcpError(str(exc), code="simulation_error",
                                                  retryable=live_retry.transient(exc)) from exc
                    elif simulation.scenario:
                        return {"booking_urls": []}
                    else:
                        result = anyio.run(runner)
                    if search and not isinstance(result.get("options"), list):
                        raise FlightsMcpError("Invalid flight response", code="upstream_response_invalid")
                except FlightsMcpError as exc:
                    if evidence is not None:
                        evidence["errors"].append(exc.code)
                    raise
                if evidence is not None:
                    evidence["successes"].append(name)
                if "options" in result:
                    out.update(trace.preview(result["options"]))
                else:
                    out["result"] = result
                return result

        def retryable(exc):
            if isinstance(exc, FlightsMcpError):
                return exc.retryable or exc.code in {
                    "mcp_runtime_error", "mcp_tool_error", "upstream_response_invalid"
                }
            return live_retry.transient(exc)

        payload = live_retry.lookup("返程航班" if name == "search_return_flights" else "航班初查",
                                    invoke, retryable=retryable) if search else invoke()
    except Exception:
        logger.warning(
            "MCP tool call failed",
            extra={
                "provider": "mcp",
                "operation": name,
                "elapsed_ms": round((perf_counter() - started_at) * 1000, 1),
            },
            exc_info=True,
        )
        raise

    logger.info(
        "MCP tool call completed",
        extra={
            "provider": "mcp",
            "operation": name,
            "elapsed_ms": round((perf_counter() - started_at) * 1000, 1),
        },
    )
    return payload


def search_flights(
    *,
    legs: list[dict[str, Any]],
    trip_type: str,
    passengers: dict[str, int] | None,
    seat: str,
    language: str,
    currency: str,
    timeout_seconds: int = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    return call_tool(
        "search_flights",
        {
            "legs": legs,
            "trip_type": trip_type,
            "passengers": passengers,
            "seat": seat,
            "language": language,
            "currency": currency,
        },
        timeout_seconds=timeout_seconds,
    )


def search_return_flights(
    *,
    outbound_selection_handle: str,
    legs: list[dict[str, Any]],
    trip_type: str,
    passengers: dict[str, int] | None,
    seat: str,
    language: str,
    currency: str,
    timeout_seconds: int = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    return call_tool(
        "search_return_flights",
        {
            "outbound_selection_handle": outbound_selection_handle,
            "legs": legs,
            "trip_type": trip_type,
            "passengers": passengers,
            "seat": seat,
            "language": language,
            "currency": currency,
        },
        timeout_seconds=timeout_seconds,
    )


def resolve_booking_urls(
    *,
    itinerary: dict[str, Any],
    legs: list[dict[str, Any]],
    trip_type: str,
    passengers: dict[str, int] | None,
    seat: str,
    language: str,
    currency: str,
    timeout_seconds: int = DEFAULT_TOOL_TIMEOUT_SECONDS,
) -> list[str]:
    payload = call_tool(
        "resolve_booking_urls",
        {
            "itinerary": itinerary,
            "legs": legs,
            "trip_type": trip_type,
            "passengers": passengers,
            "seat": seat,
            "language": language,
            "currency": currency,
        },
        timeout_seconds=timeout_seconds,
    )
    return list(payload.get("booking_urls") or [])
