#!/usr/bin/env python3
"""Backtest trend.py's rule on as many years as the ETFs have existed (Yahoo Finance
adjusted closes, so dividends count). Writes memory/trend-backtest.md.

PASS MARK, written 2026-12-26 before the first run. The rule goes live only if, after costs:
  (a) its yearly return beats SPY's, or
  (b) its worst drop is at most two thirds of SPY's AND its yearly return is within
      1 percentage point of SPY's.
The other rows are there to show how fragile the result is. They are NOT candidates.
"""
import os
from datetime import date

from trend import CASH, MONTHS, RISKY, momentum, month_ends, targets

COST = 0.0005   # per side
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory", "trend-backtest.md")


def simulate(closes, risky=RISKY, months=MONTHS, first=None):
    """Signal at month-end close, trade at the NEXT day's close. {date: equity}."""
    dates = sorted(set.intersection(*(set(c) for c in closes.values())))
    ends = month_ends(dates, dates[-1])
    trades = {}
    for i in range(months, len(ends)):
        nxt = dates[dates.index(ends[i]) + 1]
        if first is None or nxt >= first:
            trades[nxt] = targets(momentum(closes, ends, i, months), risky)
    start = min(trades)
    cash, units, curve = 1.0, {}, {}
    for d in dates:
        if d < start:
            continue
        eq = cash + sum(u * closes[s][d] for s, u in units.items())
        if d in trades:
            old = {s: u * closes[s][d] for s, u in units.items()}
            new = {s: w * eq for s, w in trades[d].items()}
            eq -= COST * sum(abs(new.get(s, 0) - old.get(s, 0)) for s in set(old) | set(new))
            units, cash = {s: w * eq / closes[s][d] for s, w in trades[d].items()}, 0.0
        curve[d] = eq
    return curve, trades


def stats(curve):
    ds = sorted(curve)
    yrs = (ds[-1] - ds[0]).days / 365.25
    peak, dd = 0, 0
    for d in ds:
        peak = max(peak, curve[d])
        dd = min(dd, curve[d] / peak - 1)
    return {"cagr": (curve[ds[-1]] / curve[ds[0]]) ** (1 / yrs) - 1, "dd": dd, "growth": curve[ds[-1]] / curve[ds[0]]}


def yearly(curve):
    out, prev = {}, curve[min(curve)]
    for y in sorted({d.year for d in curve}):
        end = curve[max(d for d in curve if d.year == y)]
        out[y], prev = end / prev - 1, end
    return out


def passes(r, spy):
    return r["cagr"] > spy["cagr"] or (r["dd"] >= spy["dd"] * 2 / 3 and r["cagr"] >= spy["cagr"] - 0.01)


def main():
    import yfinance as yf
    df = yf.download(RISKY + [CASH], start="2002-01-01", auto_adjust=True, progress=False)["Close"].dropna()
    closes = {s: {ts.date(): float(v) for ts, v in df[s].items()} for s in RISKY + [CASH]}
    rule, trades = simulate(closes)
    start = min(rule)
    spy = {d: closes["SPY"][d] for d in rule}
    noq = [s for s in RISKY if s != "QQQ"]
    rows = [("**The rule**", rule), ("SPY, bought and held", spy)]
    for name, kw in [("Without QQQ (picked with hindsight)", {"risky": noq}),
                     ("Without QQQ or GLD", {"risky": [s for s in noq if s != "GLD"]}),
                     ("6-month ranking", {"months": 6}), ("9-month ranking", {"months": 9})]:
        rows.append((name, simulate(closes, first=start, **kw)[0]))
    st = {n: stats(c) for n, c in rows}
    ok = passes(st["**The rule**"], st["SPY, bought and held"])
    L = [f"# ETF trend backtest, {start} to {max(rule)}", "",
         f"Run {date.today()}. {len(trades)} monthly decisions, {COST*100:.2f}% cost per side, dividends included.", "",
         f"**Result against the pass mark set beforehand: {'PASS' if ok else 'FAIL'}**", "",
         "| | Per year | $200 became | Worst drop |", "|---|---|---|---|"]
    L += [f"| {n} | {s['cagr']*100:+.1f}% | ${200*s['growth']:.0f} | {s['dd']*100:.1f}% |" for n, s in st.items()]
    mid = sorted(rule)[len(rule) // 2]
    L += ["", f"Halves (split {mid}), per year:", ""]
    for n, c in rows[:2]:
        a, b = stats({d: v for d, v in c.items() if d <= mid}), stats({d: v for d, v in c.items() if d >= mid})
        L.append(f"- {n}: {a['cagr']*100:+.1f}% then {b['cagr']*100:+.1f}%; worst drop {a['dd']*100:.1f}% then {b['dd']*100:.1f}%")
    yr, ys = yearly(rule), yearly(spy)
    L += ["", "| Year | Rule | SPY |", "|---|---|---|"] + [f"| {y} | {yr[y]*100:+.1f}% | {ys[y]*100:+.1f}% |" for y in yr]
    L += ["", f"Latest holdings: {trades[max(trades)]}"]
    text = "\n".join(L) + "\n"
    with open(OUT, "w") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
