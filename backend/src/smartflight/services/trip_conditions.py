"""Merge model-interpreted timing changes and check calendar constraints."""
from datetime import timedelta


def resolve(trip, today, old=None):
    previous = old if old and trip.same_trip else None
    # Project the model's service scopes before computing dates or saving the turn.
    confirmed = set(trip.confirmed_fields)
    if trip.discard_stay_dates and not trip.hotels:
        trip.arrival = trip.departure = trip.duration_days = None
        trip.anchor_date = trip.offset_days = trip.weekday = trip.week_offset = None
        trip.fixed_end = trip.confirm_arrival = False
        trip.duration_update = "clear"
        confirmed.difference_update({"arrival","departure","visit_start","duration_days"})
    if not trip.hotels:
        trip.stay_nights = trip.nightly_budget = None
        trip.stars = 0
        confirmed.difference_update({"stay_nights", "nightly_budget", "stars", "currency"})
    if trip.only_5a:
        confirmed.add("only_5a")
    if not trip.fixed_end:
        confirmed.discard("departure")
    trip.confirmed_fields = sorted(confirmed)
    trip.days = []
    trip.summary = ""
    trip.visit_start = None
    trip.pending_arrival = None
    if trip.planning:
        trip.sights = True

    if trip.duration_update == "keep" and previous:
        trip.duration_days = previous.duration_days
    elif trip.duration_update == "keep" and trip.fixed_end and trip.arrival and trip.departure:
        # There is no prior duration to keep. Compute the inclusive span below
        # from the two confirmed dates, independent of the number of hotel nights.
        trip.duration_days = None
    elif trip.duration_update in ("clear", "derive"):
        trip.duration_days = None
        if trip.duration_update == "clear" and not trip.fixed_end:
            trip.departure = None

    if previous and previous.pending_arrival and trip.confirm_arrival:
        trip.arrival = previous.pending_arrival
        trip.visit_delay = previous.visit_delay
    elif trip.anchor_date is not None and trip.offset_days is not None:
        trip.arrival = trip.anchor_date + timedelta(days=trip.offset_days)
    elif trip.weekday is not None and trip.week_offset is not None:
        # The model supplies the calendar meaning. Python only computes the date.
        day = today + timedelta(days=7*trip.week_offset + trip.weekday-today.isoweekday())
        if day < today:
            trip.pending_arrival = day + timedelta(days=7)
            trip.arrival = None
            if not trip.fixed_end:
                trip.departure = None
        else:
            trip.arrival = day
    elif previous and previous.pending_arrival and not trip.arrival:
        trip.pending_arrival = previous.pending_arrival

    if trip.visit_delay is None:
        trip.visit_delay = previous.visit_delay if previous else 0
    if trip.arrival and trip.visit_delay:
        trip.visit_start = trip.arrival + timedelta(days=trip.visit_delay)
    # The model supplies units. Only the calendar conversion belongs here.
    if trip.hotels and trip.stay_nights is not None and not trip.planning:
        trip.duration_days = trip.stay_nights + 1
    start = trip.visit_start or trip.arrival
    if start and trip.duration_days and not trip.fixed_end:
        trip.departure = start + timedelta(days=trip.duration_days-1)
        trip.confirmed_fields = [k for k in trip.confirmed_fields if k != "departure"]
    elif start and trip.departure and trip.duration_days is None and trip.duration_update != "clear":
        count = (trip.departure-start).days+1
        if 1 <= count <= 90:
            trip.duration_days = count
    if trip.planning and trip.duration_days:
        trip.days = [f"第{i+1}天" for i in range(trip.duration_days)]
    return trip


def questions(trip):
    """Return one clarification and independent readiness flags for mixed requests."""
    if trip.pending_arrival:
        day = trip.pending_arrival
        return f"本周指定的日期已过。你是指 {day} 从{trip.origin or '出发地'}出发并抵达{trip.city or '目的地'}，{day+timedelta(days=trip.visit_delay or 0)} 开始游玩吗？", False, False
    needs_trip = trip.planning or (trip.flights and trip.hotels)
    missing = []
    if (trip.hotels or trip.sights or needs_trip) and not trip.city:
        missing.append("目的地")
    if needs_trip and trip.flights and not trip.origin:
        missing.append("出发城市")
    if trip.hotels or (needs_trip and trip.flights):
        if not trip.arrival:
            missing.append("出发日期" if needs_trip else "入住日期")
        if not trip.departure and not trip.duration_days:
            missing.append("游玩天数或返程日期" if needs_trip else "住几晚或哪天退房")
    elif trip.planning and not trip.duration_days:
        missing.append("游玩天数")
    problem = ""
    if trip.arrival and trip.departure:
        delta = (trip.departure-trip.arrival).days
        if delta < 0 or (delta == 0 and trip.hotels and trip.duration_days != 1):
            problem = "退房或返程日期有误，请确认正确的日期。"
        elif trip.fixed_end and trip.duration_days and (trip.departure-(trip.visit_start or trip.arrival)).days+1 != trip.duration_days:
            problem = f"按{trip.duration_days}天计算与指定的{trip.departure}不一致。请确认以天数还是指定日期为准。"
    if problem:
        return problem, False, False
    if trip.hotels and trip.arrival and trip.departure == trip.arrival:
        missing.append("退房日期（需晚于入住日期）")
    prompt = "请补充" + "、".join(missing) + "。" if missing else ""
    if prompt and trip.city and trip.hotels and not needs_trip and not trip.arrival and trip.duration_days:
        prompt = f"{trip.city}住{trip.duration_days-1}晚，哪天入住？"
    return prompt, not needs_trip or bool(trip.origin and trip.city and trip.arrival), bool(trip.city and trip.arrival and trip.departure and trip.departure>trip.arrival)
