"""Protocol regression only. Real model and browser acceptance is recorded separately."""
from smartflight.services.trip_graph import Turn
from smartflight.services.travel import Trip


def test_distinct_queries_with_identical_option_numbers_do_not_alias():
    trip=Trip.model_validate(dict(flights=True,hotels=False,sights=False,only_5a=False))
    turn=Turn(trip,'test',{},'',[])
    turn.remember_query('flights',dict(departure_date='2026-12-09'),dict(flights=[dict(price=168)]))
    turn.remember_query('flights',dict(departure_date='2026-12-11'),dict(flights=[dict(price=148)]))
    selected=[dict(query_id=1,option=1,total_price=168,suitability='去程'),
              dict(query_id=2,option=1,total_price=148,suitability='返程')]
    answer=dict(summary='两个独立报价',selected_flights=selected)
    assert turn.valid('finish',dict(reason='完成',final_answer=answer))
    selected[0]['total_price']=316
    assert not turn.valid('finish',dict(reason='完成',final_answer=answer))
    selected[0].update(total_price=168,query_id=2)
    assert not turn.valid('finish',dict(reason='完成',final_answer=answer))
    selected[0]['query_id']=999
    assert not turn.valid('finish',dict(reason='完成',final_answer=answer))


def test_both_cities_remain_available_after_new_query(monkeypatch):
    from smartflight.services import trip_graph
    trip=Trip.model_validate(dict(flights=False,hotels=False,sights=True,only_5a=False))
    turn=Turn(trip,'test',{},'',[])
    monkeypatch.setattr(trip_graph.sights,'nearby_places',lambda city:[dict(name=city,url='/same-fixture')])
    turn.lookup('nearby','杭州')
    turn.lookup('nearby','上海')
    assert {row['city'] for row in turn.observed_sights()['nearby']}=={'杭州','上海'}
    assert [query['query_id'] for query in turn.queries]==[1,2]
