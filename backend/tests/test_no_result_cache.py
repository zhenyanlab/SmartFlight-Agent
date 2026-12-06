"""Run with either checkout's backend Python using -m pytest test_no_result_cache.py."""
from uuid import uuid4
from langgraph.graph import StateGraph, START, END
from smartflight.agent.agent import memory
from smartflight.agent.state import AgentState
from smartflight.routers import chat
from smartflight.services import booking


def test_no_result_cache(tmp_path, monkeypatch):
    # Isolate the real response writer. The only external inputs are synthetic offers.
    monkeypatch.setattr(booking, "_RESULT_SET_STORE_ROOT", tmp_path, raising=False)
    monkeypatch.setattr(chat, "rephrase_recommendation_as_assistant", lambda *a, **kw: None)
    sid = uuid4().hex
    marker = "TEST" + uuid4().hex
    query = dict(trip="one_way", from_airport="PEK", to_airports=["MIG"],
                 departure_date="2027-05-01", passengers=1, seat_classes="economy")
    segment = dict(from_airport=dict(code="PEK"), to_airport=dict(code="MIG"),
                   departure=dict(date=(2027,5,1), time=(8,0)),
                   arrival=dict(date=(2027,5,1), time=(11,0)),
                   flight_number="CA123", flight_number_airline_code="CA", duration=180)
    offer = dict(trip="one_way", from_airport="PEK", to_airport="MIG", price=500,
                 airlines=["CA"], flights=[segment], duration=180, is_direct=True,
                 outbound_selection_handle=marker)
    answers = iter([[offer], [dict(offer, price=620)], []])
    saver = type(memory)()
    builder = StateGraph(AgentState)
    def provider(state):
        return {"flight_choices": next(answers)}
    builder.add_node("provider", provider)
    builder.add_edge(START, "provider")
    builder.add_edge("provider", END)
    graph = builder.compile(checkpointer=saver)
    config = {"configurable": {"thread_id": sid}}
    leaks = set()
    for expected in ([500], [620], []):
        state = graph.invoke({"flight_query":query, "user_input":"北京到绵阳"}, config)
        events = list(chat._iter_response_events(state, "北京到绵阳", sid))
        response = next(e["data"] for e in events if e["type"] == "completed")
        assert [f.price for f in response.flights or []] == expected
        assert graph.get_state(config).values["flight_query"] == query
        for name, data in [
            ("LangGraph", (saver.storage, saver.writes, saver.blobs)),
            ("booking memory", (getattr(booking, "_result_sets_by_session", {}),
                                getattr(booking, "_queries", {}))),
        ]:
            if marker in repr(data):
                leaks.add(name)
        if any(marker.encode() in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()):
            leaks.add("booking disk")
    assert not leaks, "Provider result retained in " + ", ".join(sorted(leaks))
