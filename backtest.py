#!/usr/bin/env python3
"""Backtest the opening-range breakout (ORB) day-trading rule and some variants.

Uses Alpaca 5-minute bars (IEX feed) for the day bot's watchlist over the last
N trading days and writes memory/backtest.md. Runs in GitHub Actions
(.github/workflows/backtest.yml) because that is where Alpaca is reachable.

Simulation (mirrors daytrade.py as closely as 5-minute bars allow):
  - Opening range = 9:30-9:45 ET high/low.
  - From 9:50 to 11:30 ET, at each completed 5-min bar, a symbol qualifies if
    that bar closed above its OR high and the stop (OR midpoint) is 0.2%-3%
    below the close. The strongest breakout is bought at the NEXT bar's open.
  - Stop = OR midpoint, target = entry + 2 x risk. Within a bar, if both are
    touched the stop is assumed first (conservative). Gaps through the stop
    fill at the bar open. Otherwise exit at the close of the 15:05 bar (on
    early-close days, 20 minutes before the close).
  - One trade a day, 90% of equity, 0.02% cost per side.

Usage:  python backtest.py [days]      (default 250)
"""
import os
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
WATCHLIST = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD"]
COST = 0.0002
POSITION_PCT = 0.90
TUNED_FROM = date(2025, 12, 22)   # first day of the data the live filters were chosen on
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory", "backtest.md")

VARIANTS = {
    # name: (min_breakout_pct, max_breakout_pct, regime_filter, description)
    "A baseline (old live rule)": (0.0, None, False, "any breakout above the OR high"),
    "B min breakout 0.2%": (0.2, None, False, "skip tiny breakouts"),
    "C max breakout 1%": (0.0, 1.0, False, "skip late/chased breakouts"),
    "D min 0.2% + max 1%": (0.2, 1.0, False, "B and C together"),
    "E regime only": (0.0, None, True, "trade only if SPY closed above its 20-day average yesterday"),
    "F D + regime (live rule)": (0.2, 1.0, True, "B, C and the regime filter"),
}


# ---------------- pure simulation (tested offline) ----------------

def day_trade(bars_by_sym, day, min_bo, max_bo, close=time(16, 0)):
    """bars_by_sym: {sym: [bar dicts with t (aware NY), o,h,l,c]} for one day.
    Returns a trade dict or None."""
    open_t = datetime.combine(day, time(9, 30), NY)
    or_end = open_t + timedelta(minutes=15)
    entry_start, entry_end = datetime.combine(day, time(9, 50), NY), datetime.combine(day, time(11, 30), NY)
    # last bar held: ends at 15:10 ET, or 20 min before an early close (as in daytrade.py)
    flat_bar = min(datetime.combine(day, time(15, 5), NY), datetime.combine(day, close, NY) - timedelta(minutes=25))
    ranges = {}
    for s, bars in bars_by_sym.items():
        first = [b for b in bars if open_t <= b["t"] < or_end]
        if len(first) >= 3:
            ranges[s] = (max(b["h"] for b in first), min(b["l"] for b in first))
    if not ranges:
        return None
    # candidate check times = completion times of 5-min bars
    times = sorted({b["t"] + timedelta(minutes=5) for bars in bars_by_sym.values() for b in bars
                    if b["t"] >= or_end and entry_start <= b["t"] + timedelta(minutes=5) <= entry_end})
    for check in times:
        best = None
        for s, (orh, orl) in ranges.items():
            done = [b for b in bars_by_sym[s] if b["t"] + timedelta(minutes=5) == check]
            if not done:
                continue
            c = done[0]["c"]
            if c <= orh:
                continue
            bo = (c / orh - 1) * 100
            stop = (orh + orl) / 2
            risk = c - stop
            if not (0.002 * c <= risk <= 0.03 * c):
                continue
            if bo < min_bo or (max_bo is not None and bo > max_bo):
                continue
            if best is None or bo > best[1]:
                best = (s, bo, stop)
        if best:
            s, bo, stop = best
            later = [b for b in bars_by_sym[s] if b["t"] >= check]
            if not later:
                return None
            entry = later[0]["o"]
            if entry <= stop:
                continue
            target = entry + 2 * (entry - stop)
            for b in later:
                if b["o"] <= stop:
                    return _trade(s, day, entry, b["o"], "stop (gap)", bo)
                if b["l"] <= stop:
                    return _trade(s, day, entry, stop, "stop", bo)
                if b["h"] >= target:
                    return _trade(s, day, entry, target, "target", bo)
                if b["t"] >= flat_bar:
                    return _trade(s, day, entry, b["c"], "close", bo)
            return _trade(s, day, entry, later[-1]["c"], "close", bo)
    return None


def _trade(sym, day, entry, exit_, reason, bo):
    ret = (exit_ / entry - 1) - 2 * COST
    return {"day": day, "sym": sym, "entry": entry, "exit": exit_, "reason": reason,
            "breakout": bo, "ret": ret}


def regime_ok(spy_daily, day):
    """SPY's last close before `day` above its 20-day simple average."""
    past = [c for d, c in spy_daily if d < day][-20:]
    return len(past) == 20 and past[-1] > sum(past) / 20


def summarise(trades, n_days):
    eq, peak, mdd, wins = 1.0, 1.0, 0.0, 0
    for t in trades:
        eq *= 1 + POSITION_PCT * t["ret"]
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
        wins += t["ret"] > 0
    n = len(trades)
    return {"trades": n, "days": n_days, "win": wins / n if n else 0,
            "avg": sum(t["ret"] for t in trades) / n if n else 0,
            "total": eq - 1, "mdd": mdd}


# ---------------- data + report ----------------

def fetch(days):
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
    key = os.environ.get("DT_ALPACA_API_KEY") or os.environ["ALPACA_API_KEY"]
    sec = os.environ.get("DT_ALPACA_SECRET_KEY") or os.environ["ALPACA_SECRET_KEY"]
    cl = StockHistoricalDataClient(key, sec)
    end = datetime.now(NY) - timedelta(days=1)
    start = end - timedelta(days=int(days * 1.5) + 40)
    raw = cl.get_stock_bars(StockBarsRequest(symbol_or_symbols=WATCHLIST, start=start, end=end,
                                             timeframe=TimeFrame(5, TimeFrameUnit.Minute),
                                             feed=DataFeed.IEX)).data
    by_day = defaultdict(lambda: defaultdict(list))
    for s in WATCHLIST:
        for b in raw.get(s, []):
            t = b.timestamp.astimezone(NY)
            if time(9, 30) <= t.time() < time(16, 0):
                by_day[t.date()][s].append({"t": t, "o": b.open, "h": b.high, "l": b.low, "c": b.close})
    daily = cl.get_stock_bars(StockBarsRequest(symbol_or_symbols="SPY", start=start, end=end,
                                               timeframe=TimeFrame.Day, feed=DataFeed.IEX)).data["SPY"]
    spy_daily = [(b.timestamp.astimezone(NY).date(), b.close) for b in daily]
    from alpaca.trading.client import TradingClient
    from alpaca.trading.requests import GetCalendarRequest
    cal = TradingClient(key, sec, paper=True).get_calendar(GetCalendarRequest(start=start.date(), end=end.date()))
    closes = {c.date: c.close.time() for c in cal}
    trade_days = sorted(by_day)[-days:]
    return by_day, trade_days, spy_daily, closes


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 250
    by_day, trade_days, spy_daily, closes = fetch(days)
    spy_close = dict(spy_daily)
    spy_ret = spy_close[trade_days[-1]] / spy_close[trade_days[0]] - 1 if trade_days[0] in spy_close and trade_days[-1] in spy_close else float("nan")
    rows, detail = [], {}
    for name, (mn, mx, reg, desc) in VARIANTS.items():
        trades = []
        for d in trade_days:
            if reg and not regime_ok(spy_daily, d):
                continue
            t = day_trade(by_day[d], d, mn, mx, closes.get(d, time(16, 0)))
            if t:
                trades.append(t)
        s = summarise(trades, len(trade_days))
        rows.append((name, desc, s))
        detail[name] = trades
    lines = [f"# ORB backtest — {trade_days[0]} to {trade_days[-1]} ({len(trade_days)} trading days)",
             "", f"Generated {datetime.now(NY):%Y-%m-%d %H:%M} ET by backtest.py. 5-min IEX bars, "
             f"0.02% cost per side, 90% of equity per trade, one trade a day. "
             f"SPY buy-and-hold over the same days: {spy_ret*100:+.1f}%.", "",
             "| Variant | Rule | Trades | Win rate | Avg / trade | Total | Max drawdown |",
             "|---|---|---|---|---|---|---|"]
    for name, desc, s in rows:
        lines.append(f"| {name} | {desc} | {s['trades']} | {s['win']*100:.0f}% | {s['avg']*100:+.2f}% | "
                     f"{s['total']*100:+.1f}% | {s['mdd']*100:.1f}% |")
    half = trade_days[len(trade_days) // 2]
    lines += ["", f"## Robustness: first half (to {half}) vs second half", "",
              "A rule that only works in one half was probably luck.", "",
              "| Variant | 1st half total | 1st half win | 2nd half total | 2nd half win |", "|---|---|---|---|---|"]
    for name in VARIANTS:
        a = summarise([t for t in detail[name] if t["day"] < half], 0)
        b = summarise([t for t in detail[name] if t["day"] >= half], 0)
        lines.append(f"| {name} | {a['total']*100:+.1f}% ({a['trades']}) | {a['win']*100:.0f}% | "
                     f"{b['total']*100:+.1f}% ({b['trades']}) | {b['win']*100:.0f}% |")
    years = sorted({d.year for d in trade_days})
    lines += ["", "## Year by year", "",
              f"F was chosen on {TUNED_FROM} onward, so only the days before that are a fair test of it.", "",
              "| Variant | " + " | ".join(str(y) for y in years) + f" | Before {TUNED_FROM} (unseen) |",
              "|---" * (len(years) + 2) + "|"]
    for name in VARIANTS:
        cells = []
        for sel in [lambda t, y=y: t["day"].year == y for y in years] + [lambda t: t["day"] < TUNED_FROM]:
            r = summarise([t for t in detail[name] if sel(t)], 0)
            cells.append(f"{r['total']*100:+.1f}% ({r['trades']}, {r['win']*100:.0f}% won)" if r["trades"] else "-")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "## Exit reasons (baseline)", ""]
    reasons = defaultdict(int)
    for t in detail["A baseline (old live rule)"]:
        reasons[t["reason"]] += 1
    lines += [f"- {k}: {v}" for k, v in sorted(reasons.items())]
    lines += ["", "## Last 15 baseline trades", "", "| Day | Stock | Breakout | Exit | Return |", "|---|---|---|---|---|"]
    for t in detail["A baseline (old live rule)"][-15:]:
        lines.append(f"| {t['day']} | {t['sym']} | +{t['breakout']:.2f}% | {t['reason']} | {t['ret']*100:+.2f}% |")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
