#!/usr/bin/env python3
"""Is the stock picking any good? Scores every pick in memory/picks.csv, taken AND
skipped, against SPY over the same days. Writes memory/scorecard.md.

If skipped stocks do as well as taken ones, the picking adds nothing and any profit
is the market or luck. Each pick is treated the same: bought at the entry day's open,
-8% stop, +15% target, checked on daily bars (stop assumed first if both are hit).
"""
import csv
import os
from datetime import datetime, timedelta

import notify
from trade import STOP_LOSS_PCT, TAKE_PROFIT_PCT

HERE = os.path.dirname(os.path.abspath(__file__))
PICKS = os.path.join(HERE, "memory", "picks.csv")
OUT = os.path.join(HERE, "memory", "scorecard.md")
ENOUGH = 30   # closed picks in each group before drawing conclusions


def outcome(bars, spy, entry_date):
    """bars/spy: {day: (open, high, low, close)}. Returns None if not traded yet."""
    days = [d for d in sorted(bars) if d >= entry_date and d in spy]
    if not days:
        return None
    entry = bars[days[0]][0]
    stop, target = entry * (1 + STOP_LOSS_PCT), entry * (1 + TAKE_PROFIT_PCT)
    end, price, how = days[-1], bars[days[-1]][3], "open"
    for d in days:
        o, h, l, _ = bars[d]
        if l <= stop:
            end, price, how = d, min(o, stop), "stop"
            break
        if h >= target:
            end, price, how = d, max(o, target), "target"
            break
    ret, spy_ret = price / entry - 1, spy[end][3] / spy[days[0]][0] - 1
    return {"ret": ret, "spy": spy_ret, "excess": ret - spy_ret, "how": how, "end": end}


def group(rs):
    n = len(rs)
    return {"n": n, "closed": sum(r["how"] != "open" for r in rs),
            "ret": sum(r["ret"] for r in rs) / n if n else 0,
            "excess": sum(r["excess"] for r in rs) / n if n else 0,
            "beat": sum(r["excess"] > 0 for r in rs) / n if n else 0}


def render(done):
    taken, skipped = group([r for p, r in done if p["taken"] == "yes"]), group([r for p, r in done if p["taken"] != "yes"])
    enough = min(taken["closed"], skipped["closed"]) >= ENOUGH
    L = ["# Pick scorecard", "", f"Updated {datetime.now():%Y-%m-%d}. Same exits for every pick; excess = return minus SPY over the same days.", "",
         "| Group | Picks | Closed | Avg return | Avg excess vs SPY | Beat SPY |", "|---|---|---|---|---|---|"]
    for name, g in (("Taken", taken), ("Skipped", skipped)):
        L.append(f"| {name} | {g['n']} | {g['closed']} | {g['ret']*100:+.1f}% | {g['excess']*100:+.1f}% | {g['beat']*100:.0f}% |")
    L += ["", "Enough closed picks to judge." if enough else f"**Too few to judge:** wait for {ENOUGH} closed picks in each group.", "",
          "| Entry | Stock | Taken | Score | Return | SPY | Excess | Status |", "|---|---|---|---|---|---|---|---|"]
    for p, r in done:
        L.append(f"| {p['entry_date']} | {p['ticker']} | {p['taken']} | {p['score'] or '-'} | {r['ret']*100:+.1f}% | "
                 f"{r['spy']*100:+.1f}% | {r['excess']*100:+.1f}% | {r['how']} |")
    msg = (f"📊 Scorecard: taken picks {taken['excess']*100:+.1f}% vs SPY ({taken['n']}), skipped {skipped['excess']*100:+.1f}% "
           f"({skipped['n']})." + ("" if enough else " Too few to judge yet."))
    return "\n".join(L) + "\n", msg


def main():
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    with open(PICKS) as f:
        picks = list(csv.DictReader(f))
    cl = StockHistoricalDataClient(os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"])
    start = datetime.fromisoformat(min(p["entry_date"] for p in picks)) - timedelta(days=1)
    raw = cl.get_stock_bars(StockBarsRequest(symbol_or_symbols=sorted({p["ticker"] for p in picks} | {"SPY"}),
                                             timeframe=TimeFrame.Day, feed=DataFeed.IEX,
                                             adjustment=Adjustment.ALL, start=start)).data
    bars = {s: {b.timestamp.date().isoformat(): (b.open, b.high, b.low, b.close) for b in v} for s, v in raw.items()}
    done = [(p, r) for p in picks if (r := outcome(bars.get(p["ticker"], {}), bars["SPY"], p["entry_date"]))]
    text, msg = render(done)
    with open(OUT, "w") as f:
        f.write(text)
    print(text)
    notify.send(msg)


if __name__ == "__main__":
    main()
