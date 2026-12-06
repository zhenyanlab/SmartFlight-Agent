"""Query the ministry's public directory using its own page client, without a snapshot."""
from datetime import date
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright, Error as BrowserError

from . import trace, live_retry

URL = "https://www.mct.gov.cn/zwfw/wycx/5ajlyjq/"
_FETCH = """async params => {
    const response = await $.ajax({
        type: 'POST', url: urlIp + '/scenicspot', timeout: 12000,
        data: {data: encrypt_ecb(JSON.stringify(params), smKey)}
    });
    return JSON.parse(decrypt_ecb(response.data, smKey));
}"""


def fetch_directory():
    return live_retry.lookup("文旅部名录", _fetch_directory,
        retryable=lambda exc: isinstance(exc, (BrowserError, KeyError, ValueError))
        or live_retry.transient(exc))


def _fetch_directory():
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(URL, wait_until="domcontentloaded", timeout=20000)
            page.locator(".table_cons a[href*=xq]").first.wait_for(timeout=15000)
            number = 1
            while True:
                params = dict(pageSize="100", pageNum=str(number), ssName="", province="", ssYear="")
                with trace.call("HTTP", "文旅部 POST /scenicspot", params) as out:
                    data = page.evaluate(_FETCH, params)
                    info = data["pagination"]
                    if int(info["current"]) != number or not data["list"]:
                        raise ValueError("Invalid directory page")
                    out.update(count=len(data["list"]), pages=info["totalPage"])
                    for item in data["list"]:
                        rows.append(dict(name=item["ssName"], region=item["province"],
                                         year=str(item["ssYear"]),
                                         url=URL+"xq/?"+urlencode({"uuid":item["uuid"]})))
                if number >= int(info["totalPage"]):
                    break
                number += 1
        finally:
            browser.close()
    if len({r["url"] for r in rows}) != len(rows) or len(rows) != int(info["total"]):
        raise ValueError("Incomplete directory")
    return dict(as_of=date.today().isoformat(), source=URL, items=rows)
