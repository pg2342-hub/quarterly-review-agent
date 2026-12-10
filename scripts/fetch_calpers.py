"""Fetch the CalPERS Private Equity Program Fund Performance Review table and cache it as CSV.

    python scripts/fetch_calpers.py                 # fetch the live page
    python scripts/fetch_calpers.py --html page.html  # parse a copy saved with curl -L (the www3 host
                                                      # serves an incomplete certificate chain to Python)

Writes data/raw/calpers/pep_funds.csv (one row per active fund, figures in dollars as published)
and data/raw/calpers/source.json (URL, fetch date, the as-of date stated on the page).
"""

import csv
import datetime as dt
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qr import config as C  # noqa: E402

COLS = ["fund", "vintage", "committed", "cash_in", "cash_out", "cash_out_and_remaining", "net_irr", "multiple"]


def money(s):
    s = s.replace("$", "").replace(",", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    v = int(round(float(s.strip("()")))) if s and s not in ("-", "N/A") else 0
    return -v if neg else v


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--html":
        page = Path(sys.argv[2]).read_text(encoding="utf-8", errors="ignore")
        final_url = "https://www3.calpers.ca.gov/a/investments/about-investment-office/investment-organization/pep-fund-performance"
    else:
        req = urllib.request.Request(C.CALPERS_URL, headers={"User-Agent": "Mozilla/5.0 " + C.UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            page = r.read().decode("utf-8", "ignore")
            final_url = r.geturl()
    as_of = re.search(r"performance of all active PE partnership investments\s+as\s+of\s+([A-Za-z]+ \d+, \d{4})", page)
    as_of = dt.datetime.strptime(as_of.group(1), "%B %d, %Y").date().isoformat()
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        cells = [re.sub(r"\s+", " ", c).strip() for c in cells]
        if len(cells) != 8 or not cells[1].isdigit():
            continue
        # Footnote markers ("N/M 1") are dropped; IRR and multiple are kept as text.
        irr, mult = (re.sub(r"\s+\d+$", "", c) for c in cells[6:8])
        rows.append([cells[0], int(cells[1]), *(money(c) for c in cells[2:6]), irr, mult])
    rows.sort(key=lambda r: r[0])
    out = ROOT / "data/raw/calpers"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "pep_funds.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        w.writerows(rows)
    meta = {
        "source": C.CALPERS_URL,
        "served_from": final_url,
        "fetched": dt.date.today().isoformat(),
        "as_of": as_of,
        "funds": len(rows),
        "note": "Remaining value = cash_out_and_remaining - cash_out. Figures are CalPERS's own, in dollars.",
    }
    (out / "source.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
