"""Protocol boundaries only; browser + real-model acceptance is recorded separately."""
from copy import deepcopy
from smartflight.services import trip_graph, travel


def turn(**kwargs):
    return trip_graph.Turn(travel.Trip.model_validate(dict(flights=False,hotels=False,sights=True,only_5a=False)),
                          '查询景点并交付行程', {'sights':None,'route':None}, '', [], **kwargs)


def answer(**kwargs):
    return dict(summary='实际交付内容',selected_flights=[],**kwargs)


def test_unfinished_plan_cannot_silently_finish_or_disappear():
    t=turn()
    t.set_plan([dict(id=1,content='查询景点',status='in_progress')])
    assert not t.valid('finish',dict(reason='完成',final_answer=answer()))
    assert not t.valid('finish',dict(reason='完成',final_answer=answer(),plan=[]))
    assert t.valid('ask',dict(reason='需要用户决定',question='游玩哪座城市？'))


def test_completed_task_requires_real_reference_and_public_reason():
    t=turn()
    task=dict(id=1,content='查询景点',status='completed',reason='已有结果',evidence=[])
    assert t.plan_errors([task])
    task['evidence']=[dict(source='query',id=999)]
    assert t.plan_errors([task])
    t.remember_query('nearby',dict(city='杭州'),dict(rows=[dict(name='西湖')]),summary='一条景点')
    task['evidence']=[dict(source='query',id=1)]
    assert not t.plan_errors([task])
    task['reason']=''
    assert t.plan_errors([task])


def test_atomic_final_plan_can_cite_actual_answer_and_tool_observations():
    t=turn()
    t.record('route',summary='已生成路线')
    t.set_plan([dict(id=1,content='交付路线',status='in_progress')])
    plan=[dict(id=1,content='交付路线',status='completed',reason='按查询结果交付',
               evidence=[dict(source='observation',id=1),dict(source='answer',id=1,section='rows')])]
    assert not t.valid('finish',dict(reason='完成',final_answer=answer(),plan=plan))
    final=answer(columns=['安排'],rows=[['游览西湖']])
    assert t.valid('finish',dict(reason='完成',final_answer=final,plan=plan))
    next(tool for tool in t.tools() if tool.name=='finish').invoke(dict(reason='完成',final_answer=final,plan=plan))
    assert t.accepted and t.todos[0]['status']=='completed'
    assert t.deliveries[0]['answer']['rows']==[['游览西湖']]


def test_partial_and_cancelled_tasks_do_not_need_fake_completion():
    t=turn()
    plan=[dict(id=1,content='用户不再需要的查询',status='cancelled',reason='用户取消'),
          dict(id=2,content='核实预约',status='blocked',reason='当前工具没有预约库存')]
    assert not t.valid('finish',dict(reason='部分交付',final_answer=answer(),plan=plan))
    assert t.valid('finish',dict(reason='部分交付',final_answer=answer(notes=['未核实预约库存。']),plan=plan))


def test_plan_state_keeps_ids_and_sources_across_turns_without_cross_session_leak(monkeypatch):
    storage={}
    monkeypatch.setattr(trip_graph.persistence,'state_get',lambda sid,key,default=None:deepcopy(storage.get((sid,key),default)))
    monkeypatch.setattr(trip_graph.persistence,'state_put',lambda sid,key,value:storage.__setitem__((sid,key),deepcopy(value)))
    first=turn(session_id='a')
    first.set_plan([dict(id=1,content='确认需求',status='completed',reason='用户原话已明确',evidence=[dict(source='user',id=1)])])
    first.record('nearby',summary='已查询')
    second=turn(session_id='a')
    assert second.todos==first.todos and second.observations==first.observations
    assert [x['id'] for x in second.requests]==[1,2]
    other=turn(session_id='b')
    assert other.todos==[] and other.observations==[]
    assert other.plan_errors([dict(id=1,content='引用别人的结果',status='completed',reason='结果',evidence=[dict(source='observation',id=1)])])


def test_simple_query_can_finish_without_forced_plan():
    t=turn()
    assert t.valid('finish',dict(reason='简单答复',final_answer=answer()))


def test_plan_update_can_share_batch_with_independent_lookup():
    t=turn()
    update=dict(name='write_todos',args=dict(todos=[dict(id=1,content='查景点',status='in_progress')]))
    lookup=dict(name='nearby',args=dict(city='杭州',reason='用户选择杭州'))
    assert t.valid_calls([update,lookup],t.available())
    assert not t.valid_calls([update,update],t.available())


def test_unfinished_plan_feedback_returns_to_same_model_for_correction():
    import json
    from types import SimpleNamespace
    from langchain_core.messages import AIMessage,SystemMessage,ToolMessage
    t=turn()
    t.set_plan([dict(id=1,content='确认用户需求',status='in_progress')])
    incomplete=dict(name='finish',args=dict(reason='完成',final_answer=answer()),id='first',type='tool_call')
    corrected=dict(name='finish',args=dict(reason='按原话核对',final_answer=answer(),plan=[
        dict(id=1,content='确认用户需求',status='completed',reason='用户已给出需求',evidence=[dict(source='user',id=1)])]),id='second',type='tool_call')
    requests=[]
    def handler(request):
        requests.append(request)
        return SimpleNamespace(result=[AIMessage(content='',tool_calls=[incomplete if len(requests)==1 else corrected])])
    request=SimpleNamespace(state={},tools=t.tools(),system_message=SystemMessage(content='test'),messages=[])
    request.override=lambda **changes:SimpleNamespace(**changes)
    result=trip_graph.Dispatch(t).wrap_model_call(request,handler)
    feedback=next(m for m in requests[1].messages if isinstance(m,ToolMessage))
    assert json.loads(feedback.content)['plan_errors']['finish'][0]['task']==1
    assert result.result[0].tool_calls==[corrected]
    assert not t.accepted and t.todos[0]['status']=='in_progress'  # No tool executed by validation.
