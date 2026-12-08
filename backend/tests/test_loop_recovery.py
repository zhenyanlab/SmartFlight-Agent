"""Graph/protocol regression with a scripted model, not real-model acceptance."""
import pytest
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from smartflight.services import trip_graph, travel


class ScriptedModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def make_turn():
    return trip_graph.Turn(travel.Trip(flights=False, hotels=False, sights=False, only_5a=False),
                           '请交付结果', {}, '', [])


def finish(call_id):
    return AIMessage(content='', tool_calls=[dict(name='finish', id=call_id,
        args=dict(reason='完成', final_answer=dict(summary='已交付', selected_flights=[])))])


def test_three_rejections_are_graph_observations_then_finish():
    t = make_turn()
    bad = [AIMessage(content='', tool_calls=[dict(name='finish', id=f'bad-{i}',
            args=dict(reason='缺少交付参数'))]) for i in range(3)]
    model = ScriptedModel(responses=[*bad, finish('good')])
    agent = create_agent(model, tools=t.tools(), system_prompt=trip_graph.SYSTEM, middleware=[trip_graph.Dispatch(t)])
    result = agent.invoke({'messages':[('user', '请交付结果')]}, {'recursion_limit':40})
    errors = [m for m in result['messages'] if isinstance(m,ToolMessage) and m.status=='error']
    assert [m.tool_call_id for m in errors] == ['bad-0','bad-1','bad-2']
    assert t.accepted and t.closed
    assert len(t.deliveries) == 1
    assert t.queries == []


def test_rejections_remain_bounded_by_graph_budget():
    t = make_turn()
    model = ScriptedModel(responses=[AIMessage(content='',tool_calls=[
        dict(name='finish',id=f'invalid-{i}',args=dict(reason='没有答案'))]) for i in range(10)])
    agent = create_agent(model,tools=t.tools(),system_prompt=trip_graph.SYSTEM,middleware=[trip_graph.Dispatch(t)])
    with pytest.raises(GraphRecursionError):
        agent.invoke({'messages':[('user','请交付结果')]},{'recursion_limit':12})
    assert not t.accepted and not t.deliveries


@pytest.mark.parametrize('bad', [
    AIMessage(content='尚未通过交付接口'),
    AIMessage(content='',tool_calls=[dict(name='unknown',id='unknown',args={})]),
    AIMessage(content='',tool_calls=[dict(name='nearby',id='missing-city',args=dict(reason='缺少城市'))]),
    AIMessage(content='',invalid_tool_calls=[dict(name='nearby',id='malformed',args='{',error='Invalid JSON')]),
])
def test_empty_unknown_and_missing_parameters_return_to_model(bad):
    t=make_turn()
    agent=create_agent(ScriptedModel(responses=[bad,finish('good')]),tools=t.tools(),
                       system_prompt=trip_graph.SYSTEM,middleware=[trip_graph.Dispatch(t)])
    result=agent.invoke({'messages':[('user','请交付结果')]},{'recursion_limit':20})
    assert t.closed and t.accepted and len(t.deliveries)==1
    assert any(o['tool']=='validation' and o['status']=='not_executed' for o in t.observations)
    assert t.queries==[]


def test_invalid_batch_does_not_partially_execute_valid_calls():
    t=make_turn()
    batch=AIMessage(content='',tool_calls=[
        dict(name='write_todos',id='plan',args=dict(todos=[dict(id=1,content='不应执行',status='pending')])),
        dict(name='finish',id='invalid-batch',args=dict(reason='结束',final_answer=dict(summary='答复',selected_flights=[]))),
    ])
    agent=create_agent(ScriptedModel(responses=[batch,finish('good')]),tools=t.tools(),
                       system_prompt=trip_graph.SYSTEM,middleware=[trip_graph.Dispatch(t)])
    result=agent.invoke({'messages':[('user','请交付结果')]},{'recursion_limit':20})
    assert t.todos==[] and t.accepted
    assert len([m for m in result['messages'] if isinstance(m,ToolMessage) and m.status=='error'])==2
