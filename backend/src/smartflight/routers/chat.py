"""Chat / flight search API endpoints."""

from __future__ import annotations

from smartflight.services import travel, sights, trace
import json
import logging
from asyncio import TimeoutError as AsyncTimeoutError, wait_for
from collections.abc import Iterator
from queue import Empty
from threading import Thread
from time import perf_counter
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from smartflight.services.chat_formatting import format_graph_flight
from smartflight.services.booking import (
    get_latest_intent,
    remember_latest_intent,
    resolve_booking_url,
    remember_query, offer_id,
)
from smartflight.services.alerts import cancel_active_alerts, create_alert, get_alert, list_alerts
from smartflight.services.emailer import send_test_email
from smartflight.services.nlu import run_flight_search
from smartflight.config import settings
from smartflight.services import simulation

from smartflight.services.progress import (
    cancel_progress,
    emit_completed,
    emit_activity,
    emit_error,
    emit_progress,
    is_progress_cancelled,
    ProgressCancelledError,
    register_progress_queue,
    unregister_progress_queue,
)
from smartflight.services.recommendation_text import rephrase_recommendation_as_assistant
from smartflight.logging_config import copy_request_context, get_request_context, set_request_context

from smartflight.routers import workspace as local_files
from smartflight.services.flights_mcp import flight_evidence

router = APIRouter()
logger = logging.getLogger(__name__)
class ChatContext(BaseModel):
    profile_defaults: str | None = None
    timeZone: str | None = None
    location: str | None = None
    filters: list[dict[str, str]] | None = None

class ChatRequest(BaseModel):
    """Chat request body."""

    message: str
    session_id: str = Field(default_factory=lambda: f"chat-{uuid4()}")  # Unique conversation id unless client supplies one
    context: ChatContext | None = None
    workspace: local_files.Access | None = None


class FlightLeg(BaseModel):
    """A single leg of a journey (e.g. Outbound or Inbound)."""
    airlineCode: str
    departure: str
    arrival: str
    duration: str
    duration_minutes: int
    stops: str
    stopCount: int
    stopAirports: list[str]


class FlightOption(BaseModel):
    """Flight option for response, containing one or more legs."""

    id: str
    price: float
    tripType: str
    legs: list[FlightLeg]
    bookingUrl: str | None = None


class ChatResponse(BaseModel):
    """Chat response body."""

    reply: str
    questions: list[str] = Field(default_factory=list)
    choices: list[str] = Field(default_factory=list)
    attractions: dict | None = None
    itinerary: list[str] = Field(default_factory=list)
    overview: str = ""
    hotel_summary: str = ""
    hotels: list[dict] = Field(default_factory=list)
    flights: list[FlightOption] | None = None
    resultSetId: str | None = None
    alertId: str | None = None
    alertStatus: str | None = None
    description_of_recommendation: str | None = None
    intent: dict | None = None


class BookingUrlRequest(BaseModel):
    session_id: str
    result_set_id: str
    flight_id: str


class BookingUrlResponse(BaseModel):
    bookingUrl: str


class TestEmailRequest(BaseModel):
    to_email: str | None = None


class TestEmailResponse(BaseModel):
    status: str
    recipient: str


class AlertSummary(BaseModel):
    id: str
    session_id: str
    email: str
    status: str
    created_at: str
    expires_at: str
    notified_at: str | None = None
    last_error: str | None = None
    flight_query: dict
    flight_preference: dict
    metadata: dict


def _to_alert_summary(record) -> AlertSummary:
    return AlertSummary(
        id=record.id,
        session_id=record.session_id,
        email=record.email,
        status=record.status,
        created_at=record.created_at.isoformat(),
        expires_at=record.expires_at.isoformat(),
        notified_at=record.notified_at.isoformat() if record.notified_at else None,
        last_error=record.last_error,
        flight_query=dict(record.flight_query or {}),
        flight_preference=dict(record.flight_preference or {}),
        metadata=dict(record.metadata or {}),
    )


def _build_intent(result: dict) -> dict:
    return {
        "lookup": result.get("lookup"),
        "flight_query": result.get("flight_query"),
        "clarification": result.get("clarification"),
        "flight_preference": result.get("flight_preference"),
        "error_message": result.get("error_message"),
    }


def _build_route_info(query: dict) -> str:
    origin_str = query.get("from_airport", "Unknown Origin")
    destinations = query.get("to_airports", [])

    if not destinations:
        destination_str = "anywhere"
    elif len(destinations) > 2:
        destination_str = f"several destinations (including {destinations[0]}, {destinations[1]})"
    else:
        destination_str = " and ".join(destinations)

    departure_date = query.get("departure_date")
    return_date = query.get("return_date")
    trip_type = query.get("trip")

    date_info = f" on {departure_date}" if departure_date else ""
    if trip_type == "round_trip" and return_date:
        date_info += f" (returning {return_date})"

    return f"from {origin_str} to {destination_str}{date_info}"


def _new_progress_id(session_id: str) -> str:
    return f"{session_id}:stream:{uuid4()}"


def _iter_response_events(
    result: dict,
    message: str,
    session_id: str,
    progress_id: str | None = None,
) -> Iterator[dict]:
    intent = _build_intent(result)
    alert_request = result.get("alert_request") or {}
    intent["alert_detection"] = {
        "source": "llm" if alert_request else "unavailable",
        "intent": alert_request.get("intent"),
        "enabled": bool(alert_request.get("enabled")),
        "email": (alert_request.get("email") or "").strip() or None,
    }

    logger.info(
        "alert_detection source=%s intent=%s enabled=%s email_present=%s",
        intent["alert_detection"]["source"],
        alert_request.get("intent"),
        bool(alert_request.get("enabled")),
        bool((alert_request.get("email") or "").strip()),
    )

    alert_email = (alert_request.get("email") or "").strip()
    alert_enabled = bool(alert_request.get("enabled"))
    alert_intent = str(alert_request.get("intent") or "").strip().lower()
    query_from_result = intent.get("flight_query") or {}
    clarification = intent.get("clarification") or {}

    def _create_alert_from_available_query() -> tuple[str | None, str | None]:
        if simulation.scenario or not alert_enabled or not alert_email:
            return None, None

        alert_query = query_from_result
        alert_preference = intent.get("flight_preference") or {}
        if not alert_query:
            latest_intent = get_latest_intent(session_id) or {}
            alert_query = latest_intent.get("flight_query") or {}
            alert_preference = latest_intent.get("flight_preference") or alert_preference

        if not alert_query:
            return None, None

        alert_record = create_alert(
            session_id=session_id,
            email=alert_email,
            flight_query=alert_query,
            flight_preference=alert_preference,
            metadata={"source": "chat"},
        )
        return alert_record.id, alert_record.status

    def _cancel_alerts_if_requested() -> tuple[str | None, str | None]:
        if alert_intent != "cancel":
            return None, None
        cancelled = cancel_active_alerts(session_id=session_id, email=alert_email or None)
        if cancelled:
            return f"Okay, I cancelled {cancelled} active alert(s).", "cancelled"
        return "There were no active alerts to cancel.", "cancelled"

    if alert_intent == "clarify":
        yield {"type":"completed","data":ChatResponse(reply="请明确要创建还是取消航班提醒，并注明邮箱。若要取消本会话全部提醒，请明确说明。",intent=intent)}
        return
    cancel_reply, cancel_status = _cancel_alerts_if_requested()
    if cancel_reply:
        yield {
            "type": "completed",
            "data": ChatResponse(
                reply=cancel_reply,
                flights=None,
                resultSetId=None,
                alertId=None,
                alertStatus=cancel_status,
                description_of_recommendation=None,
                intent=intent,
            ),
        }
        return

    if intent.get("error_message"):
        alert_id, alert_status = _create_alert_from_available_query()
        reply = intent["error_message"]
        if alert_id:
            reply += f" I will notify {alert_email} when any matching flight appears."
        yield {
            "type": "completed",
            "data": ChatResponse(
                reply=reply,
                flights=None,
                resultSetId=None,
                alertId=alert_id,
                alertStatus=alert_status,
                description_of_recommendation=None,
                intent=intent,
            ),
        }
        return

    if clarification and not clarification.get("can_search", True):
        yield {
            "type": "completed",
            "data": ChatResponse(
                reply=clarification.get("question") or "Could you share a bit more detail about the trip?",
                flights=None,
                resultSetId=None,
                alertId=None,
                alertStatus=None,
                description_of_recommendation=None,
                intent=intent,
            ),
        }
        return

    yield {
        "type": "progress",
        "stage": "preparing_results",
        "message": "Preparing results for display...",
    }

    query = query_from_result
    preference = intent.get("flight_preference") or {}
    if query and not result.get("alternate_lookup"):
        remember_latest_intent(session_id, query, preference)
    route_info = _build_route_info(query)
    graph_flights = result.get("flight_choices") or []
    result_set_id = str(uuid4())
    alert_id: str | None = None
    alert_status: str | None = None

    if graph_flights:
        remember_query(session_id, result_set_id, query)
        reply = f"Found {len(graph_flights)} flight option(s) {route_info}. See details below."
        flight_options = [
            FlightOption(**{**format_graph_flight(choice, idx), "id": offer_id(choice), "bookingUrl": None})
            for idx, choice in enumerate(graph_flights, start=1)
        ]
    else:
        reply = ("本次查询没有符合条件的航班。要调整日期或机场再查吗？"
                 if result.get("reply_language") == "zh" else "No matching flights were found for your request.")
        flight_options = None
        result_set_id = None
        alert_id, alert_status = _create_alert_from_available_query()
        if alert_id:
            reply = f"No matching flights right now. I will notify {alert_email} when any matching flight appears."

    if result.get("flight_warning"):
        reply = result["flight_warning"] + " " + (reply if flight_options else "已查到的部分没有符合筛选条件的航班。")
    yield {
        "type": "progress",
        "stage": "writing_recommendation",
        "message": "Generating recommendation summary...",
    }

    description_of_recommendation = None
    if not is_progress_cancelled(progress_id):
        description_of_recommendation = rephrase_recommendation_as_assistant(
            query.get("description_of_recommendation"),
            flight_query=query,
            flight_count=len(flight_options) if flight_options else 0,
        )

    yield {
        "type": "completed",
        "data": ChatResponse(
            reply=reply,
            flights=flight_options,
            resultSetId=result_set_id,
            alertId=alert_id,
            alertStatus=alert_status,
            description_of_recommendation=description_of_recommendation,
            intent=intent,
        ),
    }


@router.get("/tools")
def tool_catalog():
    return {"tools":trace.catalog()}


@router.get("/attractions")
def attractions(city: str = Query(..., min_length=1, max_length=100), only_5a: bool = False):
    return sights.search(city, only_5a)


def _run_chat_request_sync(message, user_context, session_id, progress_id=None, on_event=None, directory=None):
    if not settings.llm_enabled:
        return _run_flight_only(message,user_context,session_id,progress_id,on_event)
    emit_progress(progress_id, "starting_pipeline", "正在整理行程和查询条件")
    try:
        trip = travel.interpret(message, session_id, user_context)
    except ProgressCancelledError:
        raise
    except Exception:
        logger.warning("Travel routing unavailable")
        emit_activity(progress_id, "需求解析失败，请重试。", status="error")
        response = ChatResponse(reply=travel.recovery_question(session_id))
        if on_event:
            on_event({"type": "completed", "data": response})
        return response
    if directory:
        try:
            local_files.snapshot(directory.workspace_key, trip)
        except Exception:
            emit_activity(progress_id, "工作目录写入失败，本轮条件未保存。", status="warn")
        else:
            emit_activity(progress_id, "已将确认条件写入本地工作目录。", status="ok")
    if trip.stop_lookup:
        response = ChatResponse(reply="好的，本轮不再查询。已保留的条件可在「用户意图」查看。")
        emit_activity(progress_id, "用户已拒绝继续查询，本轮未发起旅行查询。", status="ok")
        if on_event:
            on_event({"type":"completed","data":response})
        return response
    question, flight_ready, hotel_ready = travel.trip_conditions.questions(trip)
    want_sights = trip.sights or trip.only_5a or bool(trip.days)
    if question:
        emit_activity(progress_id, question, status="warn", summary="保留已知条件，只补充缺失或冲突的信息。")
    flight_message = travel.flight_input(trip, message) if trip.flights else message
    if user_context.get("profile_defaults"):
        flight_message += "\n个人默认偏好（仅用于本次涉及的航班条件，用户原话优先，不能授权通知）：" + user_context["profile_defaults"]
    tasks = [name for name, enabled in (("航班", trip.flights), ("住宿", trip.hotels),
             ("国家 5A 景区" if trip.only_5a else "景点", want_sights), ("逐日规划", trip.days)) if enabled]
    with trace.call("参数","Trip → Python 路由",dict(flights=trip.flights,hotels=trip.hotels,
            sights=trip.sights,only_5a=trip.only_5a,days=len(trip.days))) as out:
        out["tasks"]=tasks
        out["routes"]=[
            {"tool":"graph.invoke","selected":trip.flights and flight_ready,"rule":"需要机票且行程条件齐全"},
            {"tool":"sights.search","selected":not trip.pending_arrival and want_sights and bool(trip.city),"rule":"sights 或 only_5a 为真，或需要逐日规划"},
            {"tool":"POST /api/hotels","selected":trip.hotels and hotel_ready,
             "rule":"hotels 为真，且城市、入住日、退房日齐全"},
            {"tool":"RouteDays","selected":not trip.pending_arrival and bool(trip.days and trip.city and want_sights),"rule":"查询返回后筛选地点，再首次编排路线"}
        ]
        if want_sights:
            out["sights.search"]=dict(place=trip.city,only_5a=trip.only_5a)
        if trip.flights:
            out["graph_input"]=flight_message
        if question:
            out["clarification"] = question
        if trip.hotels and not hotel_ready:
            out["hotel_status"]="住宿条件不完整或日期冲突，本轮未查询"
        out["resolved"] = trip.model_dump(mode="json", exclude={"summary","days","flight_request"})
    details = [trip.city] if trip.city else []
    if trip.hotels:
        details += [str(d) for d in (trip.arrival,trip.departure) if d]
        details.append(f"{trip.adults} 位成人")
        if trip.nightly_budget:
            details.append(f"每晚不超过 {trip.nightly_budget} {trip.currency}")
    if trip.days:
        details.append(f"{len(trip.days)} 天")
    plan = "本轮处理" + "、".join(tasks) if tasks else "需要补充旅行信息"
    emit_activity(progress_id, plan, status="ok", summary=" · ".join(details + [plan]))
    from smartflight.services import trip_graph

    def flight_job(alternate=None):
        try:
            context = dict(user_context or {}, reply_language=trip.reply_language,
                           original_request=message,
                           merged_flight=trip.model_dump(mode="json", include={
                               "origin","city","arrival","departure","adults","one_way",
                               "confirmed_fields","preferences","flight_request"}))
            if trip.anchor_date and trip.offset_days is not None and trip.arrival:
                context["resolved_departure"] = trip.arrival.isoformat()
            return _run_flight_only(flight_message,context,session_id,progress_id,alternate=alternate)
        except ProgressCancelledError:
            raise
        except Exception:
            emit_activity(progress_id,"航班查询失败",status="error")
            return ChatResponse(reply="航班查询失败，暂时无法核实。要按原条件再查吗？",intent={"error_message":"航班查询失败"})

    jobs = {}
    if not trip.pending_arrival:
        if trip.flights and flight_ready:
            jobs["flights"] = flight_job
        if trip.hotels and hotel_ready:
            jobs["hotels"] = lambda: travel.hotel_result(trip)
        if want_sights and trip.city:
            jobs["sights"] = None
            if trip.days:
                jobs["route"] = None

    def reconcile(state):
        response = state.get("flights") or ChatResponse(reply="")
        coverage = state.get("flight_coverage", [])
        if len(coverage) > 1:
            # Preserve every airport's outcome. The last airport cannot speak for the city.
            response.reply = "本轮分机场查询：" + "。".join(coverage) + "。"
            if not response.flights and state.get("flight_incomplete"):
                response.reply += "部分或全部查询未成功，无法据此判断全市是否有票。"
        messages = [response.reply, question, state.get("followup")]
        labels = {"flights":"机票","hotels":"酒店","sights":"景点","route":"路线"}
        for key, reason in state.get("skipped", {}).items():
            messages.append(f"已跳过{labels[key]}。{reason}")
        if "hotels" in state:
            response.hotel_summary,response.hotels = state["hotels"]
        response.attractions = state.get("sights")
        if "route" in state:
            response.itinerary,followup = state["route"]
            messages.append(followup)
            if response.itinerary and trip.visit_start:
                response.overview = f"{trip.origin or ''}出发，{trip.arrival} 抵达{trip.city}，{trip.visit_start} 开始游览。"
        clarification = (response.intent or {}).get("clarification") or {}
        flight_question = clarification.get("question") if not clarification.get("can_search", True) else None
        asked = state.get("asked")
        response.questions = list(dict.fromkeys(q for q in (question, asked or flight_question) if q))
        if asked and flight_question and response.reply == flight_question:
            messages[0] = ""
        if response.questions:
            options = state.get("choices") or trip.answer_options
            response.choices = list(dict.fromkeys(x.strip() for x in options if x.strip()))[:3]
            messages.extend(response.questions)
        response.reply = "\n".join(dict.fromkeys(x for x in messages if x))
        return response

    response = trip_graph.run(trip,message,jobs,reconcile,question,travel.recent_requests(session_id))
    if simulation.scenario:
        response.reply = simulation.notice + "\n" + response.reply
    if on_event:
        on_event({"type":"completed","data":response})
    return response


def _run_flight_only(
    message: str,
    user_context: dict,
    session_id: str,
    progress_id: str | None = None,
    on_event=None,
    *, alternate=None,
) -> ChatResponse:
    start = perf_counter()
    logger.info(
        "Chat pipeline started",
        extra={
            "session_id": session_id,
            "progress_id": progress_id,
            "message_length": len(message),
        },
    )
    with flight_evidence() as evidence:
        if alternate is None:
            result = run_flight_search(message, user_context, session_id, progress_id=progress_id)
        else:
            # Reuse only validated parameters and filters. Do not replay a conversation,
            # issue another alert, or persist an alternate airport as the user's choice.
            from smartflight.agent.search_flights import search_flights_node
            from smartflight.agent.filter_flights import filter_flights_node
            result = dict(alternate, progress_id=progress_id, session_id=session_id, alternate_lookup=True)
            with trace.call("LangGraph", "flight.alternate", alternate) as out:
                result.update(trace.node("search_flights", search_flights_node)(result))
                result.update(trace.node("filter_flights", filter_flights_node)(result))
                out.update(results=len(result.get("flight_choices") or []),
                           error=result.get("error_message"))
    attempts = len(evidence["attempts"])
    successes = len(evidence["successes"])
    clarification = result.get("clarification") or {}
    alert = result.get("alert_request") or {}
    if not successes and not result.get("error_message") and clarification.get("can_search", True) and alert.get("intent") not in ("cancel","clarify"):
        result["error_message"] = ("航班接口未返回有效响应，暂时无法核实。" if attempts
                                   else "本轮未调用航班查询接口，暂时无法核实。")
    status = ("failed" if result.get("error_message") else "needs_input" if not clarification.get("can_search", True)
              else "not_called" if not attempts else "partial" if result.get("flight_warning")
              else "success" if result.get("flight_choices") else "empty")
    result["lookup"] = dict(status=status, attempts=attempts, successful=successes,
                            error_codes=sorted(set(evidence["errors"])))
    with trace.call("参数", "flight.evidence", {}) as evidence_out:
        evidence_out.update(result["lookup"])
    result["reply_language"] = (user_context or {}).get("reply_language")
    response: ChatResponse | None = None
    for event in _iter_response_events(result, message, session_id, progress_id):
        if event["type"] == "completed":
            count = len(event["data"].flights or [])
            if count:
                label = f"返回 {count} 个航班方案"
                emit_activity(progress_id, label, status="ok",
                              summary=label+"，排序参考价格、时长、中转和航司偏好。")
            else:
                emit_activity(progress_id, "本轮没有航班卡片，请查看对话回复。", status="warn")
        if on_event is not None:
            on_event(event)
        if event["type"] == "completed":
            response = event["data"]

    if response is None:
        raise RuntimeError("Chat pipeline completed without a response.")

    elapsed_ms = (perf_counter() - start) * 1000
    logger.info(
        "Chat pipeline completed",
        extra={
            "session_id": session_id,
            "progress_id": progress_id,
            "flights_count": len(response.flights or []),
            "result_set_id": response.resultSetId,
            "elapsed_ms": round(elapsed_ms, 1),
        },
    )
    return response


def _serialize_stream_event(event: dict) -> str:
    payload = dict(event)
    if payload.get("type") == "completed" and hasattr(payload.get("data"), "model_dump"):
        payload["data"] = payload["data"].model_dump()
    return f"data: {json.dumps(payload)}\n\n"


async def _stream_chat_request(
    http_request: Request,
    chat_request: ChatRequest,
    request_context: dict[str, str],
):
    user_context = chat_request.context.model_dump() if chat_request.context else {}
    progress_id = _new_progress_id(chat_request.session_id)
    set_request_context(
        request_id=request_context.get("request_id"),
        session_id=chat_request.session_id,
        progress_id=progress_id,
    )
    progress_queue = register_progress_queue(progress_id)

    try:
        def on_event(event: dict) -> None:
            if event["type"] == "completed":
                data = event["data"].model_dump()
                with trace.call("响应","chat.completed",dict(
                        flights=len(data.get("flights") or []), hotels=len(data.get("hotels") or []),
                        days=len(data.get("itinerary") or []), attractions=bool(data.get("attractions")))) as out:
                    out["response"]=data
                emit_completed(progress_id, data)
            else:
                emit_progress(
                    progress_id,
                    event["stage"],
                    event["message"],
                )

        def run_worker() -> None:
            with trace.bind(progress_id):
                run_traced()

        def run_traced() -> None:
            try:
                logger.info(
                    "Streaming chat request received",
                    extra={
                        "session_id": chat_request.session_id,
                        "progress_id": progress_id,
                        "message_length": len(chat_request.message),
                    },
                )
                emit_progress(
                    progress_id,
                    "starting_pipeline",
                    "正在读取旅行需求…",
                )
                _run_chat_request_sync(
                    chat_request.message,
                    user_context,
                    chat_request.session_id,
                    progress_id,
                    on_event,
                    directory=chat_request.workspace,
                )
            except ProgressCancelledError:
                logger.info(
                    "Streaming chat request cancelled",
                    extra={
                        "session_id": chat_request.session_id,
                        "progress_id": progress_id,
                    },
                )
                return
            except Exception as exc:
                logger.exception(
                    "Streaming chat request failed",
                    extra={
                        "session_id": chat_request.session_id,
                        "progress_id": progress_id,
                    },
                )
                emit_error(progress_id, str(exc))

        worker_context = copy_request_context()
        worker = Thread(target=lambda: worker_context.run(run_worker), daemon=True)
        worker.start()

        while worker.is_alive() or not progress_queue.empty():
            if await http_request.is_disconnected():
                logger.info(
                    "Streaming client disconnected",
                    extra={
                        "session_id": chat_request.session_id,
                        "progress_id": progress_id,
                    },
                )
                cancel_progress(progress_id)
                break

            try:
                event = await wait_for(
                    run_in_threadpool(progress_queue.get, True, 0.5),
                    timeout=1.0,
                )
            except (Empty, AsyncTimeoutError):
                continue
            yield _serialize_stream_event(event)
    finally:
        cancel_progress(progress_id)
        unregister_progress_queue(progress_id)


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Process user message, run the flight agent pipeline, and return matching flights.
    """
    try:
        user_context = request.context.model_dump() if request.context else {}
        set_request_context(session_id=request.session_id)
        logger.info(
            "Chat request received",
            extra={
                "session_id": request.session_id,
                "message_length": len(request.message),
            },
        )
        return await run_in_threadpool(
            _run_chat_request_sync,
            request.message,
            user_context,
            request.session_id,
            None,
            directory=request.workspace,
        )
    except Exception as e:
        logger.exception(
            "Chat request failed",
            extra={"session_id": request.session_id},
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chat/booking-url", response_model=BookingUrlResponse)
async def booking_url(request: BookingUrlRequest):
    set_request_context(session_id=request.session_id)
    start = perf_counter()
    logger.info(
        "Booking URL request received",
        extra={
            "session_id": request.session_id,
            "result_set_id": request.result_set_id,
            "flight_id": request.flight_id,
        },
    )
    try:
        booking_url_value = await run_in_threadpool(
            resolve_booking_url,
            request.session_id,
            request.result_set_id,
            request.flight_id,
        )
    except HTTPException as exc:
        logger.warning(
            "Booking URL request failed",
            extra={
                "session_id": request.session_id,
                "result_set_id": request.result_set_id,
                "flight_id": request.flight_id,
                "status_code": exc.status_code,
                "elapsed_ms": round((perf_counter() - start) * 1000, 1),
            },
        )
        raise

    logger.info(
        "Booking URL request completed",
        extra={
            "session_id": request.session_id,
            "result_set_id": request.result_set_id,
            "flight_id": request.flight_id,
            "elapsed_ms": round((perf_counter() - start) * 1000, 1),
        },
    )
    return BookingUrlResponse(bookingUrl=booking_url_value)


@router.post("/email/test", response_model=TestEmailResponse)
async def test_email(
    request: TestEmailRequest,
    to_email: str | None = Query(default=None),
):
    if not settings.ENABLE_EMAIL_TEST_ENDPOINT:
        raise HTTPException(status_code=404, detail="Email test endpoint is disabled.")

    recipient = (to_email or request.to_email or settings.SMTP_FROM_EMAIL or "").strip()
    if not recipient:
        raise HTTPException(status_code=400, detail="No recipient provided. Set query to_email, body to_email, or SMTP_FROM_EMAIL.")

    try:
        await run_in_threadpool(send_test_email, recipient)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to send test email: {exc}")

    return TestEmailResponse(status="sent", recipient=recipient)


@router.get("/alerts", response_model=list[AlertSummary])
async def alerts(session_id: str = Query(..., min_length=1)):
    records = await run_in_threadpool(list_alerts, session_id)
    return [_to_alert_summary(record) for record in records]


@router.get("/alerts/{alert_id}", response_model=AlertSummary)
async def alert_detail(alert_id: str):
    record = await run_in_threadpool(get_alert, alert_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    return _to_alert_summary(record)


@router.post("/chat/stream")
async def chat_stream(request: Request, payload: ChatRequest):
    """
    Stream real backend progress updates and the final chat response.
    """
    return StreamingResponse(
        _stream_chat_request(request, payload, get_request_context()),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
