from unittest.mock import Mock

import httpx
from langgraph.graph import StateGraph, START, END

from smartflight.agent.agent import IntentMemory
from smartflight.agent.state import AgentState
from smartflight.services import sights, travel


def test_graph_returns_current_rows_but_never_checkpoints_them():
    memory = IntentMemory()
    builder = StateGraph(AgentState)
    answers = iter([[{"price": 42, "airlines": ["UNIQUE_PROVIDER_ROW"]}], []])
    builder.add_node("search", lambda state: {"flight_choices": next(answers)})
    builder.add_edge(START, "search")
    builder.add_edge("search", END)
    graph = builder.compile(checkpointer=memory)
    config = {"configurable": {"thread_id": "repeat"}}
    assert graph.invoke({"flight_query": {"from_airport": "PEK"}}, config)["flight_choices"]
    assert graph.get_state(config).values["flight_query"]["from_airport"] == "PEK"
    assert "UNIQUE_PROVIDER_ROW" not in repr((memory.storage, memory.writes, memory.blobs))
    assert graph.invoke({"user_input": "再查"}, config)["flight_choices"] == []


def test_same_place_requeries_all_sources_and_failure_never_replays(monkeypatch):
    directory = Mock(side_effect=[dict(as_of="today", source="test", items=[
        dict(name="北京景点", region="北京")]), RuntimeError("offline")])
    monkeypatch.setattr(sights, "fetch_directory", directory)
    monkeypatch.setattr(sights.time, "sleep", lambda *_: None)
    calls = []
    def get(self, url, **kwargs):
        calls.append(url)
        if "nominatim" in url:
            data = [{"lat":"39", "lon":"116"}]
        elif len(calls) == 2:
            data = {"query":{"geosearch":[dict(title="公园", lat=39, lon=116, pageid=1)]}}
        else:
            raise httpx.ReadTimeout("offline")
        return httpx.Response(200, json=data, request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx.Client, "get", get)
    first = sights.search("北京")
    second = sights.search("北京")
    assert first["official"] and first["nearby"]
    assert not second["official"] and not second["nearby"] and second["note"]
    assert directory.call_count == 2 and len(calls) == 4


def test_hotel_repeat_posts_again_and_drops_old_price(monkeypatch):
    trip = travel.Trip(flights=False, hotels=True, sights=False, only_5a=False,
        flight_request="", city="北京", arrival="2027-01-01", departure="2027-01-02",
        adults=1, currency="CNY", nightly_budget=None, summary="", days=[])
    post = Mock(side_effect=[httpx.Response(200, json=[{"price":123}],
        request=httpx.Request("POST","http://localhost")), httpx.ReadTimeout("offline")])
    monkeypatch.setattr(httpx.Client, "post", post)
    assert travel.hotel_quotes(trip)[1] == [{"price":123}]
    assert travel.hotel_quotes(trip)[1] == []
    assert post.call_count == 2


def test_trip_history_keeps_constraints_only(monkeypatch):
    trip = travel.Trip(flights=False, hotels=False, sights=True, only_5a=False,
        flight_request="", city="北京", arrival=None, departure=None, adults=1,
        currency="CNY", nightly_budget=None, summary="OLD_SUMMARY", days=["OLD_DRAFT"])
    monkeypatch.setattr(travel.llm, "client_for", lambda *_: None)
    monkeypatch.setattr(travel.llm, "extract", lambda *a, **kw: trip)
    travel.interpret("北京一日游", "no-results", {})
    saved = str(travel._history.pop("no-results"))
    assert "北京" in saved and "OLD_" not in saved
