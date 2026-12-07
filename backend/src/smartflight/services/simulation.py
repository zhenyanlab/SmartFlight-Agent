"""HTTP client for the independent supplier test service; no in-app fixtures."""
import os
from urllib.parse import urlparse

import httpx

from . import live_retry, trace

scenario = os.getenv("SMARTFLIGHT_SIMULATION", "")
if scenario not in {"", "success", "empty", "error", "sha_error"}:
    raise ValueError("Unknown simulation scenario")
base = os.getenv("SMARTFLIGHT_SUPPLIER_URL", "").rstrip("/")
freshness = os.getenv("SMARTFLIGHT_SUPPLIER_FRESHNESS", "fixed")
if freshness not in {"fixed", "increment"}:
    raise ValueError("Unknown supplier freshness mode")
if scenario:
    parsed = urlparse(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path != f"/api/v1/{scenario}" or parsed.query or parsed.fragment:
        raise ValueError("SMARTFLIGHT_SUPPLIER_URL must point to the independent service /api/v1/<scenario>")
notice = "【模拟数据】仅供测试，价格、余票和景区等级均未实时核实。"
instructions = """
This is a simulation run. All supplier results, including directory entries, are synthetic
test fixtures even when tool descriptions or the user mention live data. Evaluate the
requested behavior against the fixtures. Explicitly call them 模拟样本 in public findings.
Never claim actual flights, official verification, availability or bookability. Keep hotel
budget currency separate from flight currency. If no flight currency was requested, label
SGD without asking for confirmation.
"""


def request(path, payload):
    response = httpx.post(base + path, params={"freshness": freshness}, json=payload, timeout=5, trust_env=False)
    response.raise_for_status()
    if response.headers.get("X-Supplier-Revision") != "v1" or response.headers.get("X-Supplier-Scenario") != scenario:
        raise httpx.DecodingError("Supplier revision or scenario mismatch; refusing response", request=response.request)
    with trace.call("参数", "supplier.freshness", dict(path=path)) as out:
        out.update(request_id=response.headers.get("X-Supplier-Request-Id"),
            generated_at=response.headers.get("X-Supplier-Generated-At"),
            mode=response.headers.get("X-Supplier-Freshness"),
            sequence=int(response.headers.get("X-Supplier-Sequence", "0")))
    return response.json()


def sights(path, city, keyword=""):
    args = {"city": city, "keyword": keyword}

    def fetch():
        with trace.call("HTTP", "模拟 POST " + path, args) as out:
            rows = request(path, args)
            out.update(trace.preview(rows))
            return rows

    return live_retry.lookup("模拟景点", fetch)
