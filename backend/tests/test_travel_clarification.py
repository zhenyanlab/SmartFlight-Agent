from datetime import date
from types import SimpleNamespace
from smartflight.services.travel import hotel_quotes


def test_known_city_and_duration_only_need_start():
    trip = SimpleNamespace(city="丽江", arrival=None, departure=None, days=["一","二","三"])
    message, rows = hotel_quotes(trip)
    assert "哪天入住" in message and "2 晚" in message and "住宿城市" not in message
    assert not rows


def test_only_ask_for_missing_checkout():
    trip = SimpleNamespace(city="丽江", arrival=date(2027,1,1), departure=None, days=[])
    message, _ = hotel_quotes(trip)
    assert "退房日期" in message and "入住日期" not in message and "城市" not in message


def test_mixed_trip_keeps_original_duration_in_flight_request(monkeypatch):
    from smartflight.routers import chat
    from smartflight.services import travel
    original = "北京到绵阳 三天游览 下周五出发"
    trip = travel.Trip(flights=True, hotels=True, sights=False, only_5a=False,
        flight_request="北京到绵阳，下周五出发，往返，单人",
        origin="北京",city="绵阳",arrival=date(2026,12,11),departure=date(2026,12,13),
        adults=1,currency="CNY",nightly_budget=None,summary="",days=[])
    monkeypatch.setattr(chat.settings,"DEEPSEEK_API_KEY","dummy")
    monkeypatch.setattr(travel,"interpret",lambda *_:trip)
    monkeypatch.setattr(travel,"hotel_quotes",lambda _:("",[]))
    received=[]
    def flights(message,*args):
        received.append(message)
        return chat.ChatResponse(reply="ok")
    monkeypatch.setattr(chat,"_run_flight_only",flights)
    chat._run_chat_request_sync(original,{},"duration")
    assert original in received[0]
    assert trip.flight_request in received[0]
