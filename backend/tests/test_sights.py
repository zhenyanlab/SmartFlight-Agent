from smartflight.services import sights, travel
from smartflight.routers import chat
import pytest


@pytest.fixture(autouse=True)
def ministry(monkeypatch):
    def directory():
        return dict(as_of="2026-01-01", source="https://www.mct.gov.cn/",
                    items=[dict(name="丽江"+name, region="云南", year="2007",
                                url="https://www.mct.gov.cn/"+str(i))
                           for i,name in enumerate(["玉龙雪山", "古城"])])
    monkeypatch.setattr(sights, "fetch_directory", directory)




def test_directory(client, monkeypatch):
    monkeypatch.setattr(sights, "_nearby", lambda *_: (_ for _ in ()).throw(AssertionError()))
    data = client.get("/api/attractions", params={"city":"丽江市","only_5a":True}).json()
    assert any("玉龙雪山" in p["name"] for p in data["official"])
    assert all(p["url"].startswith("https://www.mct.gov.cn/") for p in data["official"])
    assert not data["nearby"]
    assert not sights.search("不存在的测试城市", True)["official"]


def test_agent_routes_to_directory_without_booking(monkeypatch):
    monkeypatch.setattr(chat.settings,"DEEPSEEK_API_KEY","test")
    trip = travel.Trip(sights=True, only_5a=True, flights=False, hotels=False,
        flight_request="",city="丽江",arrival=None,departure=None,adults=1,
        currency="CNY",nightly_budget=None,summary="",days=[])
    monkeypatch.setattr(travel,"interpret",lambda *_:trip)
    events=[]
    result=chat._run_chat_request_sync("丽江有哪些5A？",{},"sights-test",on_event=events.append)
    assert result.attractions["total"] >= 2
    assert not result.flights and not result.hotel_summary
    assert [e["type"] for e in events] == ["completed"]
    trip.days=["第一天","第二天"]
    monkeypatch.setattr(travel,"ground_days",lambda t,p,m:[r["name"] for r in p["official"][:2]])
    result=chat._run_chat_request_sync("安排两天",{},"sights-test")
    assert "玉龙雪山" in "".join(result.itinerary)


def test_nearby_failure_keeps_directory(monkeypatch):
    def unavailable(*args):
        raise sights.httpx.ReadTimeout("offline")
    monkeypatch.setattr(sights,"_nearby",unavailable)
    data=sights.search("丽江")
    assert data["official"] and not data["nearby"] and data["note"]


def test_activity_is_request_scoped_and_stops_on_cancel():
    from smartflight.services import progress as p
    a = p.register_progress_queue("audit-a")
    b = p.register_progress_queue("audit-b")
    try:
        p.emit_activity("audit-a", "查名录", status="ok", summary="已核对")
        assert a.get_nowait() == dict(type="activity", message="查名录", status="ok", summary="已核对")
        assert b.empty()
        p.cancel_progress("audit-a")
        p.emit_activity("audit-a", "late")
        assert a.empty()
    finally:
        p.unregister_progress_queue("audit-a")
        p.unregister_progress_queue("audit-b")
