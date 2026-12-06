"""Explicit demo server only. Every lookup makes a fresh loopback HTTP request."""
import os

import httpx
from fastapi import APIRouter, HTTPException

from . import live_retry, trace

scenario = os.getenv("SMARTFLIGHT_SIMULATION", "")
if scenario not in {"", "success", "empty", "error", "sha_error"}:
    raise ValueError("Unknown simulation scenario")
port = int(os.getenv("SMARTFLIGHT_SIM_PORT", "8010"))
base = f"http://127.0.0.1:{port}/api/mock"
notice = "【模拟数据】仅供测试，价格、余票和景区等级均未实时核实。"
instructions = """
This is a simulation run. All supplier results, including directory entries, are synthetic
test fixtures even when tool descriptions or the user mention live data. Evaluate the
requested behavior against the fixtures. Explicitly call them 模拟样本 in public findings.
Never claim actual flights, official verification, availability or bookability. Keep hotel
budget currency separate from flight currency. If no flight currency was requested, label
SGD without asking for confirmation.
"""
router = APIRouter(prefix="/api/mock", tags=["模拟数据"])


def request(path, payload):
    response = httpx.post(base + path, json=payload, timeout=5, trust_env=False)
    response.raise_for_status()
    return response.json()


def sights(path, city, keyword=""):
    args = {"city": city, "keyword": keyword}

    def fetch():
        with trace.call("HTTP", "模拟 POST " + path, args) as out:
            rows = request(path, args)
            out.update(trace.preview(rows))
            return rows

    return live_retry.lookup("模拟景点", fetch)


def empty_result(origin=None):
    if scenario == "error" or (scenario == "sha_error" and origin == "SHA"):
        raise HTTPException(503, "模拟供应商暂时不可用")
    return scenario == "empty"


@router.post("/flights")
async def flights(payload: dict):
    legs = payload.get("legs")
    if not legs or not all(isinstance(leg, dict) and all(
        leg.get(key) for key in ("origin_airport", "destination_airport", "date")
    ) for leg in legs):
        raise HTTPException(422, "需要航段、机场和日期")
    if empty_result(legs[0]["origin_airport"]):
        return {"simulated": True, "options": []}
    inbound = bool(payload.get("outbound_selection_handle"))
    leg = legs[-1] if inbound else legs[0]
    adults = (payload.get("passengers") or {}).get("adults", 1)
    options = []
    for index, (hour, price) in enumerate([(8, 168), (13, 128), (18, 148)]):
        segment = dict(leg, departure_time=f"{hour}:00", arrival_time=f"{hour+2}:30",
                       duration_minutes=150, marketing_airline_code="ZZ",
                       flight_number=str(901 + index + 10 * inbound))
        options.append(dict(segments=[segment], airlines=["模拟航空"],
                            price=price * adults, outbound_selection_handle=f"demo-{index}"))
    return {"simulated": True, "currency": payload.get("currency", "SGD"), "options": options}


@router.post("/hotels")
async def hotels(payload: dict):
    if empty_result():
        return []
    rows = []
    for name, stars, price in [("云庭", 4, 320), ("江畔", 5, 560), ("星河", 5, 820)]:
        if payload.get("stars") and int(payload["stars"]) != stars:
            continue
        if payload.get("budget") is not None and price > payload["budget"]:
            continue
        rows.append(dict(name=f"模拟·{payload.get('city', '')}{name}酒店", stars=stars,
                         price=price, currency=payload.get("currency") or "CNY",
                         rating=4.6, url="", simulated=True))
    return rows


@router.post("/directory")
async def directory(payload: dict):
    if empty_result():
        return []
    return [dict(region=region, name=name, year="模拟", url="/docs#demo-"+str(i))
            for i, (region, name) in enumerate([
                ("浙江", "杭州西湖风景区"), ("北京", "故宫博物院"),
                ("广东", "广州市白云山风景名胜区"), ("上海", "东方明珠广播电视塔"),
                ("四川", "绵阳市羌城旅游区")])]


@router.post("/sights")
async def nearby(payload: dict):
    if empty_result():
        return []
    city = payload.get("city", "")
    theme = payload.get("keyword") or "城市"
    return [dict(name=f"模拟·{city}{theme}{name}", url=f"/docs#demo-{theme}-{i}", map="")
            for i, name in enumerate(["博物馆", "公园", "文化广场"])]
