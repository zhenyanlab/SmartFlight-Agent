from unittest.mock import Mock

import httpx
from smartflight.services import sights, travel, live_retry


def test_same_place_requeries_all_sources_and_failure_never_replays(monkeypatch):
    directory = Mock(side_effect=[dict(as_of="today", source="test", items=[
        dict(name="北京景点", region="北京")]), RuntimeError("offline")])
    monkeypatch.setattr(sights, "fetch_directory", directory)
    monkeypatch.setattr(sights.time, "sleep", lambda *_: None)
    # This unit test verifies freshness, not model semantics. Real model behavior
    # is covered by the standalone supplier browser acceptance workflow.
    monkeypatch.setattr(sights, "model", lambda schema, *args: schema(nationwide=False, indices=[0]))
    monkeypatch.setattr(live_retry, "delay", lambda *_: 0)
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
    assert directory.call_count == 2 and len(calls) == 4 + live_retry.MAX_RETRIES


def test_hotel_repeat_posts_again_and_drops_old_price(monkeypatch):
    trip = travel.Trip(flights=False, hotels=True, sights=False, only_5a=False,
        flight_request="", city="北京", arrival="2027-01-01", departure="2027-01-02",
        adults=1, currency="CNY", nightly_budget=None, summary="", days=[])
    post = Mock(side_effect=[httpx.Response(200, json=[{"price":123}],
        request=httpx.Request("POST","http://localhost")),
        *[httpx.ReadTimeout("offline") for _ in range(live_retry.MAX_RETRIES + 1)]])
    monkeypatch.setattr(httpx.Client, "post", post)
    monkeypatch.setattr(live_retry, "delay", lambda *_: 0)
    assert travel.hotel_quotes(trip)[1] == [{"price":123}]
    assert travel.hotel_quotes(trip)[1] == []
    assert post.call_count == 2 + live_retry.MAX_RETRIES


def test_trip_history_keeps_constraints_only(monkeypatch):
    saved_state = {}
    monkeypatch.setattr(travel.persistence, "state_get", lambda *args: [])
    monkeypatch.setattr(travel.persistence, "state_put", lambda sid, namespace, value: saved_state.update(value=value))
    trip = travel.Trip(flights=False, hotels=False, sights=True, only_5a=False,
        flight_request="", city="北京", arrival=None, departure=None, adults=1,
        currency="CNY", nightly_budget=None, summary="OLD_SUMMARY", days=["OLD_DRAFT"])
    monkeypatch.setattr(travel.llm, "client_for", lambda *_: Mock())
    monkeypatch.setattr(travel.llm, "extract", lambda *a, **kw: trip)
    travel.interpret("北京一日游", "no-results", {})
    saved = str(saved_state["value"])
    assert "北京" in saved and "OLD_" not in saved
