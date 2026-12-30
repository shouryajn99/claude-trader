#!/usr/bin/env python3
"""Read official House trade filings and score each stock the same way every time.

Source: House Clerk (disclosures-clerk.house.gov), via vendor/ptr.py (MIT, Jake
Schincariol). Writes memory/disclosures.md. Runs in GitHub Actions (disclosures.yml),
which can reach the site; Claude's workspace can't.

NOT covered: the Senate (its site needs a person to accept terms) and scanned paper
filings. Both are checked by web search during a run.

Score (set 2026-12-26, a judgement, not a proven edge; frozen so it can be tested):
Trades disclosed more than 60 days after they were made are ignored (some members file
years of old trades at once). Purchases from bulk filings (more than 15 stock buys in one
report, usually a managed account) don't count as a buyer for the +2 or as a fresh filing.
  +2  two or more members bought it in filings from the last 30 days
  +1  largest purchase is $15,001 or more
  +1  newest purchase was traded 30 days ago or less
  -2  as many members sold it as bought it
  -1  every purchase came from a bulk filing
Buyable = score 3+, a purchase filed in the last 7 days, and price not up more than
15% since the member's trade.

Usage: python disclosures.py [YYYY-MM-DD]
"""
import csv
import os
import re
import sys
import tempfile
from datetime import date, timedelta

from vendor import ptr

LOOKBACK, FRESH = 30, 7
BULK = 15
MAX_LAG = 60   # days from trade to filing
BUY_SCORE = 3
MAX_RUNUP = 0.15
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory", "disclosures.md")
TRADES = os.path.join(os.path.dirname(OUT), "house-trades.csv")
ptr.UA = "claude-trader (+https://github.com/shouryajn99/claude-trader)"


def flatten(reports):
    """[{member, filed, rows}] -> one dict per plain-stock trade (no options, funds, bonds)."""
    out = []
    for r in reports:
        rows = [x for x in r["rows"] if x.get("ticker") and x.get("asset_type") == "ST" and x.get("date")]
        n_buys = sum(x["type"] == "P" for x in rows)
        for x in rows:
            side = "buy" if x["type"] == "P" else "sell" if x["type"].startswith("S") else None
            lag = (date.fromisoformat(r["filed"]) - date.fromisoformat(x["date"])).days
            if side and 0 <= lag <= MAX_LAG:
                out.append({"member": r["member"], "filed": r["filed"], "ticker": x["ticker"], "side": side,
                            "traded": x["date"], "low": x.get("amount_low") or 0,
                            "amount": x["amount"], "bulk": side == "buy" and n_buys > BULK})
    return out


def score(trades, today):
    """Trades filed within LOOKBACK days -> [{ticker, score, why, ...}], best first."""
    rows = []
    fresh_from = (today - timedelta(days=FRESH)).isoformat()
    for t in sorted({x["ticker"] for x in trades if x["side"] == "buy"}):
        buys = [x for x in trades if x["ticker"] == t and x["side"] == "buy"]
        buyers = sorted({x["member"] for x in buys})
        real = {x["member"] for x in buys if not x["bulk"]}
        sellers = {x["member"] for x in trades if x["ticker"] == t and x["side"] == "sell"}
        newest = max(x["traded"] for x in buys)
        s, why = 0, []
        for hit, pts, label in [
                (len(real) >= 2, 2, f"{len(real)} buyers"),
                (max(x["low"] for x in buys) >= 15001, 1, "$15K+"),
                ((today - date.fromisoformat(newest)).days <= 30, 1, "traded within 30d"),
                (len(sellers) >= len(buyers), -2, f"{len(sellers)} sellers"),
                (all(x["bulk"] for x in buys), -1, "bulk filing")]:
            if hit:
                s += pts
                why.append(f"{pts:+d} {label}")
        rows.append({"ticker": t, "score": s, "why": ", ".join(why) or "-", "buyers": buyers,
                     "fresh": any(x["filed"] >= fresh_from and not x["bulk"] for x in buys), "traded": newest,
                     "amount": max(buys, key=lambda x: x["low"])["amount"], "runup": None})
    return sorted(rows, key=lambda r: (-r["score"], -len(r["buyers"]), r["ticker"]))


def verdict(r):
    if r["score"] < BUY_SCORE:
        return "no: score"
    if not r["fresh"]:
        return "no: nothing filed in 7 days"
    if r["runup"] is None:
        return "check price"
    return "BUYABLE" if r["runup"] <= MAX_RUNUP else "no: already ran"


def add_runups(rows, today):
    """Price change since the newest member trade, for stocks that could qualify."""
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    cl = StockHistoricalDataClient(os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"])
    from datetime import datetime
    for r in rows:
        if r["score"] < BUY_SCORE or not r["fresh"]:
            continue
        try:
            bars = cl.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=r["ticker"], timeframe=TimeFrame.Day, feed=DataFeed.IEX,
                adjustment=Adjustment.ALL, start=datetime.fromisoformat(r["traded"]))).data[r["ticker"]]
            r["runup"] = bars[-1].close / bars[0].close - 1
        except Exception as e:
            print(f"no price for {r['ticker']}: {e}")


def fetch(today):
    since = (today - timedelta(days=LOOKBACK)).isoformat()
    index = []
    for y in sorted({today.year, (today - timedelta(days=LOOKBACK)).year}):
        try:
            index += ptr.select(ptr.load_index(y), since=since)
        except ptr.PtrError:
            if y != today.year or today.month > 1:   # a new year's index may not exist yet
                raise
    reports, unread = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for f in index:
            try:
                _, rep = ptr._fetch_and_read(f["doc_id"], f["year"], tmp, f["filed"])
            except Exception as e:
                print(f"{f['doc_id']}: {e}")
                rep = None
            if rep and rep["rows"]:
                reports.append({"member": re.sub(r" (Mr|Ms|Mrs|Dr)\b\.?", "", f"{f['first']} {f['last']}"), "filed": f["filed"], "rows": rep["rows"]})
            else:
                unread.append(f)
    return index, reports, unread


def render(today, index, trades, rows, unread):
    newest = max((f["filed"] for f in index if f["filed"]), default="none")
    L = [f"# House filings scan, {today}", "",
         f"Newest filing in the House index: **{newest}**. Later filings are NOT covered: search the web for them.", "",
         f"{len(index)} trade reports filed in the last {LOOKBACK} days, {len(trades)} plain-stock trades read. "
         "House only: check Senate filings separately. Scoring rule: see disclosures.py.", "",
         "| Stock | Score | Verdict | Buyers | Largest | Newest trade | Price since | Why |",
         "|---|---|---|---|---|---|---|---|"]
    shown = [r for r in rows if r["score"] >= 1][:30]
    for r in shown:
        who = ", ".join(r["buyers"][:4]) + (f" +{len(r['buyers'])-4}" if len(r["buyers"]) > 4 else "")
        ru = "" if r["runup"] is None else f"{r['runup']*100:+.1f}%"
        L.append(f"| {r['ticker']} | {r['score']} | {verdict(r)} | {who} | {r['amount']} | {r['traded']} | {ru} | {r['why']} |")
    L += ["", f"{len(rows)-len(shown)} other bought stocks scored too low to list."]
    if unread:
        L += ["", "## Could not be read (scans or odd layouts)", ""]
        L += [f"- {f['filed']} {f['name']}: {f['url']}" for f in unread]
    return "\n".join(L) + "\n"


def debug_recent(index, trades):
    """Printed to the run log only: the ten newest filings and how many stock trades each gave."""
    for f in sorted(index, key=lambda f: f["filed"] or "", reverse=True)[:10]:
        n = sum(t["filed"] == f["filed"] and f["last"] in t["member"] for t in trades)
        print(f"{f['filed']} {f['name']} doc {f['doc_id']}: {n} stock trades read")


def save_trades(trades):
    """Every trade the score used, so a run can add Senate trades and re-score with score()."""
    with open(TRADES, "w", newline="") as f:
        w = csv.DictWriter(f, ["member", "filed", "ticker", "side", "traded", "low", "amount", "bulk"])
        w.writeheader()
        w.writerows(sorted(trades, key=lambda t: (t["filed"], t["member"], t["ticker"], t["traded"]), reverse=True))


def main():
    today = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    index, reports, unread = fetch(today)
    if index and not reports:
        sys.exit("Every filing failed to parse: the format or the site changed.")
    trades = flatten(reports)
    debug_recent(index, trades)
    save_trades(trades)
    rows = score(trades, today)
    add_runups(rows, today)
    text = render(today, index, trades, rows, unread)
    with open(OUT, "w") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
