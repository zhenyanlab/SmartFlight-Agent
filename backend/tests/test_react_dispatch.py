"""Deterministic protocol checks; real model decisions are verified in Chrome."""
from datetime import date
from smartflight.services import trip_graph, travel, trip_conditions


def trip(**changes):
    return travel.Trip.model_validate(dict(dict(sights=False, only_5a=False, flights=False, hotels=True,
        city="杭州", arrival="2027-01-15", departure="2027-01-17"), **changes))


def test_model_parameters_override_preliminary_hotel_context_without_todos():
    received=[]
    def hotel_job(value):
        received.append(value)
        return ("东京", [{"price": 560}], "ok")
    t=trip_graph.Turn(trip(), "改查东京", {"hotels": hotel_job}, "", [])
    query=dict(city="东京",arrival="2027-01-15",departure="2027-01-18",nightly_budget=900)
    next(tool for tool in t.tools() if tool.name=="hotels").invoke(dict(query=query,reason="用户更改城市"))
    assert received[0].city=="东京" and received[0].departure==date(2027,1,18)
    assert "hotels" in t.available() and not t.todos
    args=dict(reason="已查到",final_answer=dict(summary="东京酒店每晚560元。",selected_flights=[]))
    next(tool for tool in t.tools() if tool.name=="finish").invoke(args)
    assert t.accepted and t.state["final_answer"]["summary"]==args["final_answer"]["summary"]


def test_missing_intermediate_origin_does_not_hide_flight_tool():
    from smartflight.routers.chat import ChatResponse
    received=[]
    def flight_job(parameters):
        received.append(parameters)
        return ChatResponse(reply="查到模拟报价",intent=dict(flight_query=parameters["flight_query"],flight_preference=parameters["flight_preference"],lookup=dict(status="empty",attempts=1)))
    t=trip_graph.Turn(trip(flights=True,origin=None), "SIN飞NRT", {"flights":flight_job}, "", [])
    query=dict(trip="round_trip",from_airport="SIN",to_airports=["NRT"],departure_date="2027-01-15",return_date="2027-01-18")
    next(tool for tool in t.tools() if tool.name=="flights").invoke(dict(query=query,filters=dict(direct_only=True),reason="原话含机场"))
    assert received[0]["flight_query"]["from_airport"]=="SIN"
    assert received[0]["flight_preference"]["direct_only"] is True
    assert "flights" in t.available() and t.trip.origin is None


def test_rejected_arguments_are_returned_to_model_without_semantic_repair():
    from types import SimpleNamespace
    from langchain_core.messages import AIMessage,SystemMessage,ToolMessage
    t=trip_graph.Turn(trip(), "查酒店", {"hotels":None}, "", [])
    invalid=dict(name="hotels",args=dict(reason="查询",query=dict(city="东京",arrival="2027-01-18",departure="2027-01-15")),id="a",type="tool_call")
    valid=dict(name="ask",args=dict(reason="日期倒置",question="请确认入住、退房日期。"),id="b",type="tool_call")
    requests=[]
    def handler(request):
        requests.append(request)
        return SimpleNamespace(result=[AIMessage(content="",tool_calls=[invalid if len(requests)==1 else valid])])
    request=SimpleNamespace(state={},tools=t.tools(),system_message=SystemMessage(content="测试"),messages=[])
    request.override=lambda **changes: SimpleNamespace(**changes)
    response=trip_graph.Dispatch(t).wrap_model_call(request,handler)
    feedback=[m for m in requests[1].messages if isinstance(m,ToolMessage)]
    assert feedback[0].tool_call_id=="a" and feedback[0].status=="error"
    assert response.result[0].tool_calls==[valid]
    assert invalid["args"]["query"]["arrival"]=="2027-01-18" and not t.events


def test_distinct_observed_places_with_shared_url_remain_available(monkeypatch):
    t = trip_graph.Turn(trip(hotels=False, sights=True), "补查景点", {"sights": None}, "", [])
    results = iter([[dict(name="灵隐寺公园", url="https://example.test/park")], [dict(name="西溪湿地公园", url="https://example.test/park")]])
    monkeypatch.setattr(trip_graph.sights, "search_titles", lambda *_: next(results))
    t.lookup("expand", "杭州", "灵隐寺")
    t.lookup("expand", "杭州", "西溪湿地")
    assert [row["name"] for row in t.state["sights"]["extra"]] == ["灵隐寺公园", "西溪湿地公园"]


def test_chat_exposes_route_when_model_requests_planning_without_calendar(monkeypatch):
    from smartflight.routers import chat
    interpreted = trip(hotels=False, sights=True, planning=True, days=[], duration_days=None)
    monkeypatch.setattr(chat.settings, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(travel, "interpret", lambda *args: interpreted)
    monkeypatch.setattr(travel, "recent_requests", lambda *args: [])
    def capture(trip, message, jobs, reconcile, pending, recent, user_context, session_id=None):
        assert set(jobs) == {"flights", "hotels", "sights", "route"}
        return reconcile({})
    monkeypatch.setattr(trip_graph, "run", capture)
    chat._run_chat_request_sync("请排两日游", {}, "isolated-route-capability")


def test_lodging_span_does_not_impose_sightseeing_duration():
    t = trip(planning=True, duration_days=2, fixed_end=True)
    resolved = trip_conditions.resolve(t, date(2026, 12, 7))
    question, _, hotel_ready = trip_conditions.questions(resolved)
    assert not question and hotel_ready
    assert len(resolved.days) == 2 and resolved.departure == date(2027, 1, 17)


def test_route_capability_does_not_require_precomputed_calendar():
    t = trip_graph.Turn(trip(planning=True, days=[], duration_days=None), "推荐两日行程", {"hotels": None, "sights": None, "route": None}, "", [])
    assert "route" in t.context["requested"]
    t.state["sights"] = dict(nearby=[dict(name="西湖")])
    assert "route" in t.available()


def test_calendar_does_not_invent_or_overwrite_model_duration():
    previous = trip(planning=True, duration_days=3)
    changed = trip(planning=True, duration_days=2, same_trip=True, fixed_end=True)
    assert trip_conditions.resolve(changed, date(2026, 12, 7), previous).duration_days == 2
    unknown = trip(planning=True, duration_days=None, fixed_end=True)
    assert trip_conditions.resolve(unknown, date(2026, 12, 7)).duration_days is None


def test_preliminary_scope_does_not_hide_capabilities():
    t = trip_graph.Turn(trip(hotels=False, sights=True), "只查景点", {"sights": None}, "", [])
    assert {"directory", "nearby", "expand"} <= t.available()
    assert {"flights", "hotels", "route"} <= t.available()


def test_model_schedule_is_not_replaced_by_precomputed_days():
    t = trip_graph.Turn(trip(hotels=False, sights=True, planning=True, days=["一", "二", "三"]),
        "安排两日游", {"sights": None, "route": None}, "", [])
    t.remember_query('directory',dict(city='杭州'),dict(rows=[dict(name='西湖')]))
    t.remember_query('nearby',dict(city='上海'),dict(rows=[dict(name='博物馆')]))
    assert "route" in t.available() and t.selection is None
    args = dict(reason="用户需要两天", plan=dict(day_count=2, stops=[
        dict(day=1, name="西湖", activity="游览"), dict(day=2, name="博物馆", activity="参观")]))
    assert t.valid("route", args)
    next(tool for tool in t.tools() if tool.name == "route").invoke(args)
    assert len(t.draft["days"]) == 2 and t.draft["scheduled"] == ["西湖", "博物馆"]
    assert "finish" in t.available()


def test_model_schedule_requires_observed_names_and_complete_day_indices():
    from smartflight.services.visit_graph import RoutePlan, draft
    for plan in [dict(day_count=1, stops=[dict(day=1, name="未查询地点", activity="游览")]),
                 dict(day_count=2, stops=[dict(day=1, name="西湖", activity="游览")])]:
        assert draft(RoutePlan.model_validate(plan), ["西湖"])["status"] == "invalid"


def test_accept_requires_actual_answer_not_just_review_reason():
    t = trip_graph.Turn(trip(), '给我最终表格', {'hotels': None}, '', [])
    args = dict(reason='可以提交最终表格', verdict='accept', reviews=[dict(service='hotels',finding='已查到',next_action='')])
    assert not t.valid('finish', args)
    answer = dict(summary='酒店方案', columns=['酒店','价格'], rows=[['江畔酒店','561 CNY']], notes=['模拟样本'],selected_flights=[])
    assert t.valid('finish', dict(args, final_answer=answer))
    assert not t.valid('finish', dict(args, final_answer=dict(answer, rows=[['缺少价格']])) )
    assert not t.valid('finish', dict(args, final_answer=dict(answer, rows=[])))


def test_final_answer_survives_flight_response_assembly(monkeypatch):
    from types import SimpleNamespace
    from smartflight.routers.chat import ChatResponse
    answer = dict(summary='北京往返绵阳行程', columns=['日期','安排'], rows=[['2026-12-13','18:00绵阳出发，20:30抵达北京']], notes=['模拟样本'],selected_flights=[])
    class Agent:
        def __init__(self, turn):
            self.turn=turn
        def invoke(self, *args, **kwargs):
            self.turn.state['hotels']=('酒店', [])
            self.turn.review(trip_graph.TripReflection(verdict='accept',reason='已核对',reviews=[trip_graph.Finding(service='hotels',finding='已查询',next_action='')],final_answer=answer))
            self.turn.closed=True
    monkeypatch.setattr(trip_graph,'chat_model',lambda: None)
    monkeypatch.setattr(trip_graph,'create_agent',lambda *args, **kwargs: Agent(kwargs['middleware'][-1].turn))
    result=trip_graph.run(trip(),'最终表格',{'hotels':None},lambda state: ChatResponse(reply='Found 9 flight options',description_of_recommendation='I searched flights'),'',[])
    assert result.final_answer == dict(answer,selected_hotels=[])
    assert result.reply == answer['summary']
    assert result.description_of_recommendation is None
    assert result.model_dump()['final_answer']['rows'] == answer['rows']
