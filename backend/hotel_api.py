"""Local, read-only hotel search. Run in the separate hotel environment."""
import asyncio
from datetime import date
from typing import Literal
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from ghotels import AsyncGoogleHotels, SearchFilters, GHotelsError
from pydantic import BaseModel, Field

app = FastAPI(title="SmartFlight Hotels")
app.add_middleware(CORSMiddleware, allow_origins=[
    f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")
    for port in (8000, 8001, 5173)
], allow_methods=["POST"], allow_headers=["Content-Type"])
slots = asyncio.Semaphore(2)


class Stay(BaseModel):
    city: str = Field(min_length=1, max_length=100)
    arrival: date
    departure: date
    adults: int = Field(ge=1, le=6)
    currency: Literal["CNY", "SGD", "USD", "JPY"]
    stars: int | None = Field(default=None, ge=1, le=5)
    budget: int | None = Field(default=None, ge=1)


@app.post("/api/hotels")
async def search(stay: Stay):
    city = stay.city.strip()
    if not city or stay.arrival < date.today() or not 1 <= (stay.departure-stay.arrival).days <= 28:
        raise HTTPException(422, "请填写目的地，选择今天或之后入住，住 1 至 28 晚。")
    filters = SearchFilters(location={"query": city + " hotels"},
                            dates={"check_in": stay.arrival, "check_out": stay.departure},
                            guests={"adults": stay.adults}, currency=stay.currency,
                            star_classes=[stay.stars] if stay.stars else [], price_max=stay.budget)
    try:
        async with slots, AsyncGoogleHotels() as client:
            hotels = await asyncio.wait_for(client.search(filters), timeout=40)
    except (GHotelsError, TimeoutError, ValueError) as exc:
        raise HTTPException(502, "暂时无法获取酒店报价，请稍后重试。") from exc
    rows = []
    for hotel in hotels:
        if stay.stars and hotel.star_class != stay.stars:
            continue
        p = hotel.price
        if not p or (p.check_in, p.check_out, p.currency) != (stay.arrival, stay.departure, stay.currency):
            continue
        if p.amount <= 0 or (stay.budget and p.amount > stay.budget):
            continue
        params = urlencode(dict(q=hotel.name + " " + city, checkin=stay.arrival,
                                checkout=stay.departure, adults=stay.adults, curr=p.currency))
        rows.append(dict(name=hotel.name, stars=hotel.star_class,
                         rating=hotel.rating.score if hotel.rating else None,
                         price=p.amount, currency=p.currency,
                         url="https://www.google.com/travel/hotels?"+params))
    return sorted(rows, key=lambda row: row["price"])
