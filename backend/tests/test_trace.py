import json
from types import SimpleNamespace as NS
from unittest.mock import Mock
from pydantic import BaseModel
import pytest
from smartflight.services import trace, llm, progress


class Output(BaseModel):
    city: str
    optional: int = 9


def test_real_content_and_redaction(monkeypatch):
    monkeypatch.setattr(llm.settings,"DEEPSEEK_API_KEY","dummy")
    client=Mock()
    answer=NS(content='{"city":"丽江","analysis":"PRIVATE"}',reasoning_content="PRIVATE")
    client.chat.completions.create.return_value=NS(model="test",choices=[NS(message=answer)],
        usage=NS(prompt_tokens=20,completion_tokens=7,total_tokens=27))
    q=progress.register_progress_queue("one")
    try:
        with trace.bind("one"):
            llm.extract(client,model="test",messages=[dict(role="system",content="PRIVATE"),
                dict(role="user",content="sk-PRIVATE a@example.org")],response_format=Output)
        start,end=q.get_nowait(),q.get_nowait()
        assert start["detail"]["id"]==end["detail"]["id"]
        out=end["detail"]["output"]
        assert out["content"]=={"city":"丽江"} and out["usage"]["total_tokens"]==27
        assert "PRIVATE" not in json.dumps([start,end])
        assert "example.org" not in json.dumps(end)
    finally:
        progress.unregister_progress_queue("one")


def test_call_error_and_isolation():
    q=progress.register_progress_queue("two")
    try:
        with trace.bind("two"),pytest.raises(ValueError):
            with trace.call("MCP","search",{"outbound_selection_handle":"PRIVATE"}):
                raise ValueError("PRIVATE")
        with trace.call("HTTP","unbound",{}):
            pass
        start,end=q.get_nowait(),q.get_nowait()
        assert end["status"]=="error" and end["detail"]["ms"]>=0
        assert "PRIVATE" not in json.dumps([start,end]) and q.empty()
    finally:
        progress.unregister_progress_queue("two")


def test_node_delta_parent_and_branch():
    q=progress.register_progress_queue("graph-test")
    try:
        def update(state):
            with trace.call("LLM","nested",{}) as out:
                out["content"]="北京"
            return {"flight_query":{"from_airport":"PEK"}}
        with trace.bind("graph-test"):
            trace.node("extract_query",update)({"progress_id":"PRIVATE","flight_query":None})
            trace.branch("route",lambda state:"search_flights")({})
        events=[q.get_nowait()["detail"] for _ in range(6)]
        assert events[1]["parent"]==events[0]["id"]
        assert events[3]["output"]["changes"]["flight_query"]["after"]["from_airport"]=="PEK"
        assert events[-1]["output"]["next"]=="search_flights"
        assert "PRIVATE" not in json.dumps(events)
    finally:
        progress.unregister_progress_queue("graph-test")


def test_application_messages_in_order_and_nested_redaction():
    args=trace.model_args("demo",[{"role":"system","content":"旅行模板"},
        {"role":"assistant","content":'{"city":"丽江","password":"PRIVATE"}'},
        {"role":"user","content":"查酒店"}],app_messages=True)
    safe=trace.bounded(args)
    assert [m["role"] for m in safe["messages"]]==["system","assistant","user"]
    assert safe["messages"][1]["content"]["city"]=="丽江"
    assert "PRIVATE" not in json.dumps(safe)
