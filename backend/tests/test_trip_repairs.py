from datetime import date
from unittest.mock import Mock
import httpx
import pytest
from smartflight.agent import search_flights as flights
from smartflight.agent.filter_flights import filter_flights_node
from smartflight.routers import chat
from smartflight.services import travel, trip_conditions as conditions

TODAY = date(2026,12,5)


def trip(**kw):
    return travel.Trip(**dict(dict(flights=False, hotels=True, sights=False, only_5a=False), **kw))


def mock_model(monkeypatch, *results):
    extract = Mock(side_effect=results)
    monkeypatch.setattr(travel.llm, "extract", extract)
    monkeypatch.setattr(travel.llm, "client_for", lambda *_: None)
    return extract


def test_short_replies_continue_without_reasking(monkeypatch):
    model = mock_model(monkeypatch, trip())
    ask = lambda msg: travel.interpret(msg,"stay-short",{})
    assert "目的地" in conditions.questions(ask("查酒店"))[0]
    assert "目的地" not in conditions.questions(ask("北京"))[0]
    assert "几晚" in conditions.questions(ask("2027年1月15日入住"))[0]
    result = ask("住两晚")
    assert result.departure == date(2027,1,17)
    assert conditions.questions(result)[2]
    assert ask("只看五星酒店").stars == 5
    assert ask("改成每晚500元人民币以内。").nightly_budget == 500
    assert ask("取消星级限制").stars == 0
    assert model.call_count == 1


def test_change_city_and_repeat_keep_scope_without_results(monkeypatch):
    model = mock_model(monkeypatch, trip(city="丽江", sights=True, only_5a=True, hotels=False))
    for msg in ["只查丽江5A。","改成北京，其他不变。","再查一次"]:
        t = travel.interpret(msg,"city-edit",{})
    assert t.city=="北京" and t.only_5a and not t.hotels
    assert model.call_count==1


def test_invalid_structured_reply_retries_once(monkeypatch):
    with pytest.raises(travel.ValidationError) as err:
        travel.Trip.model_validate({})
    model = mock_model(monkeypatch, err.value, trip(city="丽江"))
    t = travel.interpret("丽江玩三天，帮我查住宿","repair",{})
    assert model.call_count==2
    assert conditions.questions(t)[0]=="丽江住2晚，哪天入住？"


def test_relative_dates_and_explicit_conflict():
    t = conditions.resolve(trip(city="丽江"),"明天去丽江玩3天，只查住宿",TODAY)
    assert (t.arrival,t.departure)==(date(2026,12,6),date(2026,12,8))
    t = conditions.resolve(trip(city="北京",arrival="2027-01-15",departure="2027-01-17",
                                duration_days=2),"1月15日入住，17日退房",TODAY)
    assert t.duration_days==3 and t.fixed_end and not conditions.questions(t)[0]
    edited = conditions.resolve(conditions.local_edit("改成五天",t),"改成五天",TODAY,t)
    question,can_fly,can_stay=conditions.questions(edited)
    assert "为准" in question and not can_stay and not can_fly
    fixed=conditions.resolve(conditions.local_edit("以五天为准",edited),"以五天为准",TODAY,edited)
    assert fixed.departure==date(2027,1,19)


def test_missing_origin_does_not_block_hotel(monkeypatch):
    monkeypatch.setattr(chat.settings,"DEEPSEEK_API_KEY","dummy")
    mock_model(monkeypatch,trip(city="东京",flights=True,arrival="2027-01-15",duration_days=3))
    hotel=Mock(return_value=("东京",[]))
    flight=Mock(return_value=chat.ChatResponse(reply="ok"))
    monkeypatch.setattr(travel,"hotel_quotes",hotel)
    monkeypatch.setattr(chat,"_run_flight_only",flight)
    first=chat._run_chat_request_sync("去东京3天查机票酒店",{},"missing-origin")
    assert "出发城市" in first.reply and "入住" not in first.reply
    assert hotel.called and not flight.called
    chat._run_chat_request_sync("北京",{},"missing-origin")
    assert "北京到东京" in flight.call_args.args[0]


def test_hotel_stars_use_class_not_guest_rating(monkeypatch):
    t=conditions.resolve(trip(city="北京",arrival="2027-01-15",departure="2027-01-17"),
                         "北京五星酒店",TODAY)
    rows=[dict(stars=3,rating=5),dict(stars=None,rating=5),dict(stars=5,rating=4)]
    def post(self,url,json):
        assert json["stars"]==5
        return httpx.Response(200,json=rows,request=httpx.Request("POST",url))
    monkeypatch.setattr(httpx.Client,"post",post)
    assert travel.hotel_quotes(t)[1]==[rows[-1]]
    rows.pop()
    label, found=travel.hotel_quotes(t)
    assert not found and "未找到" in label


@pytest.mark.parametrize("payload,failed", [({"options":[]},False),({},True),(None,True)])
def test_provider_failure_survives_filter_and_reply(monkeypatch,payload,failed):
    def search(**kwargs):
        if payload is None:
            raise flights.FlightsMcpError("private provider detail")
        return payload
    monkeypatch.setattr(flights,"mcp_search_flights",search)
    monkeypatch.setattr(chat,"rephrase_recommendation_as_assistant",lambda *a,**kw:None)
    state={"flight_query":dict(trip="one_way",from_airport="PEK",to_airports=["LJG"],
           departure_date="2027-01-15",seat_classes="economy",passengers=1)}
    state.update(flights.search_flights_node(state))
    state.update(filter_flights_node(state))
    reply=list(chat._iter_response_events(state,"查票","flight-errors"))[-1]["data"].reply
    assert ("查询失败" in reply)==failed
    assert ("没有符合条件" in reply)!=failed
    assert "private provider detail" not in reply


def test_partial_routes_keep_success():
    result=flights._combine([None,[{"price":500}]])
    assert result.incomplete and result==[{"price":500}]
    with pytest.raises(flights.FlightsMcpError):
        flights._combine([None,[]])


def test_general_plan_asks_then_resumes_with_only_missing_date(monkeypatch):
    monkeypatch.setattr(chat.settings,"DEEPSEEK_API_KEY","dummy")
    mock_model(monkeypatch,trip(hotels=False),trip(city="丽江",origin="北京",planning=True,flights=True,adults=2))
    hotel=Mock(return_value=("住宿",[]))
    flight=Mock(return_value=chat.ChatResponse(reply="航班"))
    monkeypatch.setattr(chat,"_lookup_hotels",hotel)
    monkeypatch.setattr(chat,"_run_flight_only",flight)
    monkeypatch.setattr(chat,"_lookup_places",lambda *_:dict(official=[],nearby=[]))
    ask=lambda msg: chat._run_chat_request_sync(msg,{},"complete-plan")
    first=ask("帮我安排一个旅行计划")
    assert "目的地" in first.reply and "出发城市" in first.reply
    assert ask("北京出发去丽江，玩3天，2人").reply=="请补充出发日期。"
    assert not hotel.called and not flight.called
    ask("2027年1月15日出发")
    assert "2027-01-17" in flight.call_args.args[0]
    assert hotel.call_args.args[0].adults==2


def test_repeated_question_keeps_conditions_and_calls_provider_again(monkeypatch):
    monkeypatch.setattr(chat.settings,"DEEPSEEK_API_KEY","dummy")
    model=mock_model(monkeypatch,trip(city="北京",arrival="2027-01-15",departure="2027-01-17"))
    hotel=Mock(return_value=("住宿",[]))
    monkeypatch.setattr(chat,"_lookup_hotels",hotel)
    for _ in range(3):
        chat._run_chat_request_sync("查北京酒店，1月15日入住，17日退房",{},"repeat-hotel")
    assert model.call_count==1 and hotel.call_count==3


def test_conflict_can_keep_user_date():
    old=trip(city="北京",arrival="2027-01-15",departure="2027-01-17",fixed_end=True,duration_days=5)
    t=conditions.resolve(conditions.local_edit("以日期为准",old),"以日期为准",TODAY,old)
    assert t.duration_days==3 and not conditions.questions(t)[0]
