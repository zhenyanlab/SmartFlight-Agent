"""Protocol regressions complementing the real-page cases 34, 20 and 57."""
import json
from datetime import date
from smartflight.services import trip_graph, travel, simulation
from smartflight.agent import search_flights


def test_flight_response_evidence_survives_adapter_and_model_observation(monkeypatch):
    from smartflight.routers.chat import ChatResponse, FlightOption
    from smartflight.services.chat_formatting import format_graph_flight
    payload=dict(currency='SGD',coverage='independent quote, not a through ticket',
        exchange_rate=dict(cny_per_unit=5.2,source='synthetic_fixed_rate'),options=[dict(
            price=100,currency='SGD',free_checked_baggage_kg=23,punctuality_rate=.94,
            wide_body=True,vat_e_invoice=True,segments=[dict(origin_airport='HGH',destination_airport='URC',
                date='2026-12-09',departure_time='08:00',arrival_time='10:30',duration_minutes=150,
                marketing_airline_code='CA',flight_number='2000',aircraft_type='A330')])])
    monkeypatch.setattr(search_flights,'mcp_search_flights',lambda **kwargs:payload)
    choices=search_flights._search_one_way_route('HGH','URC','2026-12-09','business',1)
    rows=[FlightOption.model_validate(format_graph_flight(c,i)) for i,c in enumerate(choices)]
    trip=travel.Trip.model_validate(dict(only_5a=False,sights=False,hotels=False,flights=True,city='乌鲁木齐'))
    turn=trip_graph.Turn(trip,'查宽体机和发票',{'flights':lambda parameters:ChatResponse(reply='模拟报价',flights=rows)},'',[])
    result=json.loads(next(t for t in turn.tools() if t.name=='flights').invoke(dict(
        query=dict(trip='one_way',from_airport='HGH',to_airports=['URC'],departure_date='2026-12-09'),reason='查询')))
    fact=result['options'][0]['supplier_facts'][0]
    assert fact['wide_body'] and fact['vat_e_invoice'] and fact['free_checked_baggage_kg']==23
    assert fact['punctuality_rate']==.94 and fact['segments'][0]['aircraft_type']=='A330'
    assert fact['supplier_response_metadata']['coverage']==payload['coverage']
    assert fact['supplier_response_metadata']['exchange_rate']==payload['exchange_rate']


def test_hotel_observation_remains_json_safe_for_next_model_call():
    trip=travel.Trip.model_validate(dict(only_5a=False,sights=True,hotels=True,flights=False,city='重庆'))
    received=[]
    turn=trip_graph.Turn(trip,'重庆三日游',{'hotels':lambda p:(received.append(p) or '重庆',[], 'empty')},'',[])
    next(t for t in turn.tools() if t.name=='hotels').invoke(dict(
        query=dict(city='重庆',arrival='2026-12-12',departure='2026-12-14'),reason='查询住宿'))
    assert received[0].arrival==date(2026,12,12)
    json.dumps(turn.context,ensure_ascii=False)
    json.dumps(turn.queries,ensure_ascii=False)


def test_hourly_room_reaches_supplier_without_becoming_nightly(monkeypatch):
    query=trip_graph.HotelParameters.model_validate(dict(city='北京',arrival='2026-12-09',departure='2026-12-09',
        product_type='hourly',nightly_budget=200,rooms=1))
    sent=[]
    monkeypatch.setattr(simulation,'scenario','success')
    monkeypatch.setattr(simulation,'revision','v2')
    monkeypatch.setattr(simulation,'request',lambda path,body:sent.append(body) or [])
    trip=travel.Trip.model_validate(dict(only_5a=False,hotels=True,flights=False,sights=False,city='北京'))
    travel.hotel_result(trip.model_copy(update=query.model_dump()))
    assert sent[0]['product_type']=='hourly' and sent[0]['arrival']==sent[0]['departure']
    assert sent[0]['budget']==200


def test_room_count_and_constraints_reach_supplier(monkeypatch):
    query=trip_graph.HotelParameters.model_validate(dict(city='杭州',arrival='2026-12-22',departure='2026-12-24',
        adults=4,rooms=2,room_type='twin',min_rating=4.7,required_amenities=['non_smoking']))
    sent=[]
    monkeypatch.setattr(simulation,'scenario','success')
    monkeypatch.setattr(simulation,'revision','v2')
    monkeypatch.setattr(simulation,'request',lambda path,body:sent.append(body) or [])
    trip=travel.Trip.model_validate(dict(only_5a=False,hotels=True,flights=False,sights=False,city='杭州'))
    travel.hotel_result(trip.model_copy(update=query.model_dump()))
    assert sent[0]['rooms']==2 and sent[0]['adults']==4
    assert sent[0]['room_type']=='twin' and sent[0]['min_rating']==4.7
    assert sent[0]['required_amenities']==['non_smoking']
