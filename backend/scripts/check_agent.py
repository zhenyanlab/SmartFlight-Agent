"""Opt-in local integration checks. Calls the configured LLM and public travel sources."""
import json
from uuid import uuid4
import httpx


def main():
    session = str(uuid4())
    with httpx.Client(base_url="http://127.0.0.1:8001/api/", trust_env=False, timeout=150) as c:
        def ask(message, sid=session):
            r = c.post("chat/stream", json=dict(message=message, session_id=sid))
            r.raise_for_status()
            events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
            assert not any(e["type"]=="error" for e in events), "stream error"
            completed = [e["data"] for e in events if e["type"]=="completed"]
            assert len(completed)==1, "expected one final answer"
            return completed[0]

        data = c.get("attractions",params=dict(city="丽江",only_5a=True)).raise_for_status().json()
        names = {p["name"] for p in data["official"]}
        assert all(any(s in n for n in names) for s in ["玉龙雪山","丽江古城"])
        print("PASS directory", sorted(names),flush=True)
        first = ask("丽江有哪些国家5A景区？只查景点。")
        assert {p["name"] for p in first["attractions"]["official"]}==names
        assert not first["hotels"] and not first["flights"] and not first["attractions"]["nearby"]
        print("PASS 5A only",flush=True)
        plan = ask("只围绕刚才的两个5A景区排两天，不查机票酒店。")
        assert len(plan["itinerary"])==2 and not plan["hotel_summary"] and not plan["flights"]
        assert all(s in "".join(plan["itinerary"]) for s in ["玉龙雪山","丽江古城"])
        print("PASS follow-up",plan["itinerary"],flush=True)
        other = ask("只查北京的国家5A景区。",str(uuid4()))
        assert any("故宫" in p["name"] for p in other["attractions"]["official"])
        assert not names.intersection(p["name"] for p in other["attractions"]["official"])
        print("PASS isolated Beijing session",flush=True)
        nearby = c.get("attractions",params=dict(city="丽江")).raise_for_status().json()
        assert nearby["official"] and nearby["nearby"], nearby["note"]
        print("PASS nearby",len(nearby["nearby"]))

if __name__=="__main__":
    main()
