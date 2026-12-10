"""Fetch real daily prices and dividends for every listed ticker and cache them in data/raw/prices/.

    python scripts/fetch_prices.py

Source: the public Yahoo Finance chart endpoint (daily close, adjusted close and dividend events).
Each file records the exact URL and the fetch date. The rest of the build reads only the cache,
so results never move when the source revises a price.
"""

import datetime as dt
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qr import config as C  # noqa: E402

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={a}&period2={b}&interval=1d&events=div&includeAdjustedClose=true"


def epoch(d):
    return int(dt.datetime.combine(dt.date.fromisoformat(d), dt.time(), tzinfo=dt.timezone.utc).timestamp())


def fetch(ticker):
    url = URL.format(t=ticker, a=epoch(C.PRICE_START), b=epoch(C.PRICE_END) + 86400)
    req = urllib.request.Request(url, headers={"User-Agent": C.UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = json.load(r)
    res = raw["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    adj = res["indicators"]["adjclose"][0]["adjclose"]
    tz = dt.timezone(dt.timedelta(seconds=res["meta"]["gmtoffset"]))
    rows = []
    for ts, c, a in zip(res["timestamp"], q["close"], adj):
        if c is None:
            continue
        day = dt.datetime.fromtimestamp(ts, tz).date().isoformat()
        rows.append([day, round(c, 4), round(a, 4)])
    divs = []
    for ev in sorted((res.get("events") or {}).get("dividends", {}).values(), key=lambda e: e["date"]):
        day = dt.datetime.fromtimestamp(ev["date"], tz).date().isoformat()
        divs.append([day, round(ev["amount"], 6)])
    return {
        "ticker": ticker,
        "source": url,
        "fetched": dt.date.today().isoformat(),
        "columns": ["date", "close", "adj_close"],
        "rows": rows,
        "dividends": divs,
    }


def main():
    out = ROOT / "data/raw/prices"
    out.mkdir(parents=True, exist_ok=True)
    for t in sorted(C.all_tickers()):
        d = fetch(t)
        (out / f"{t}.json").write_text(json.dumps(d, indent=1) + "\n")
        print(t, len(d["rows"]), "days", len(d["dividends"]), "dividends")
        time.sleep(0.5)


if __name__ == "__main__":
    main()
