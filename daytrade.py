#!/usr/bin/env python3
"""Rules-only opening-range breakout (ORB) day-trading bot. PAPER ONLY.

Runs every 15 minutes during US market hours from GitHub Actions
(.github/workflows/daytrade.yml). Uses its OWN Alpaca paper account
(DT_ALPACA_API_KEY / DT_ALPACA_SECRET_KEY), separate from the copy-trading one.

The rule, once per day at most:
  1. Opening range (OR) = high/low of the first 15 minutes (9:30-9:45 ET).
  2. Between 9:50 and 11:30 ET, if no trade yet today, look at the watchlist.
     A stock qualifies if its last COMPLETED 5-minute bar closed above the OR high
     and the stop distance is sensible (0.2%-3% of price).
  3. Buy the strongest breakout with 90% of equity (fractional, market order).
  4. Stop = OR midpoint. Target = 2x the risk above entry.
  5. Sell at the stop, the target, or 15:30 ET, whichever comes first.
     Never hold overnight.

Usage:
  python daytrade.py run       # what the scheduled job runs (entry or manage)
  python daytrade.py status    # account, positions, day-trade count
  python daytrade.py scan      # show today's candidates without trading
"""
import argparse
import json
import os
import sys
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

# ---- Rules (edit here) ----
WATCHLIST = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD"]
OR_MINUTES = 15
BAR_MINUTES = 5
ENTRY_START = time(9, 50)
ENTRY_END = time(11, 30)
FLAT_BY = time(15, 30)       # two 15-min runs remain before the close in case one is late
POSITION_PCT = 0.90          # use 90% of equity on the one trade
TARGET_R = 2.0               # target = entry + 2 x risk
MIN_RISK_PCT = 0.002         # stop must be at least 0.2% below entry
MAX_RISK_PCT = 0.03          # ...and at most 3%
MAX_DAY_TRADES = 3           # stay under the pattern-day-trader count (rolling 5 days)
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory", "daytrade-log.md")


def out(data):
    print(json.dumps(data, indent=2, default=str))


def fail(msg):
    out({"ok": False, "error": msg})
    sys.exit(1)


# ---------- pure logic (tested offline) ----------

def opening_range(bars, day_open):
    """bars: list of dicts {t: aware datetime, o,h,l,c,v}. Returns (high, low) or None."""
    end = day_open + timedelta(minutes=OR_MINUTES)
    first = [b for b in bars if day_open <= b["t"] < end]
    if len(first) < OR_MINUTES // BAR_MINUTES:
        return None
    return max(b["h"] for b in first), min(b["l"] for b in first)


def last_completed_bar(bars, now):
    done = [b for b in bars if b["t"] + timedelta(minutes=BAR_MINUTES) <= now]
    return done[-1] if done else None


def plan_for(bars, day_open, now):
    """Breakout plan for one symbol, or None if it doesn't qualify."""
    rng = opening_range(bars, day_open)
    bar = last_completed_bar(bars, now)
    if not rng or not bar or bar["t"] < day_open + timedelta(minutes=OR_MINUTES):
        return None
    or_high, or_low = rng
    entry = bar["c"]
    if entry <= or_high:
        return None
    stop = round((or_high + or_low) / 2, 2)
    risk = entry - stop
    if not (MIN_RISK_PCT * entry <= risk <= MAX_RISK_PCT * entry):
        return None
    return {"entry_est": round(entry, 2), "or_high": round(or_high, 2), "or_low": round(or_low, 2),
            "stop": stop, "target": round(entry + TARGET_R * risk, 2),
            "breakout_pct": round((entry / or_high - 1) * 100, 3), "bar_time": bar["t"]}


def pick(bars_by_sym, day_open, now):
    plans = {}
    for sym, bars in bars_by_sym.items():
        p = plan_for(bars, day_open, now)
        if p:
            plans[sym] = p
    if not plans:
        return None, plans
    best = max(plans, key=lambda s: plans[s]["breakout_pct"])
    return best, plans


def exit_reason(price, stop, target, now_ny):
    if now_ny.time() >= FLAT_BY:
        return "flat by close"
    if price <= stop:
        return "stop"
    if price >= target:
        return "target"
    return None


# ---------- Alpaca plumbing ----------

def clients():
    key = os.environ.get("DT_ALPACA_API_KEY")
    secret = os.environ.get("DT_ALPACA_SECRET_KEY")
    if not key or not secret:
        fail("Set DT_ALPACA_API_KEY and DT_ALPACA_SECRET_KEY (the day-trading paper account).")
    if os.environ.get("ALPACA_PAPER", "true").lower() != "true":
        fail("Refusing to run: ALPACA_PAPER must be 'true'. This bot is paper-only.")
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.trading.client import TradingClient
    return TradingClient(key, secret, paper=True), StockHistoricalDataClient(key, secret)


def fetch_bars(data, symbols, day_open, now):
    from alpaca.data.enums import DataFeed
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
    req = StockBarsRequest(symbol_or_symbols=symbols, timeframe=TimeFrame(BAR_MINUTES, TimeFrameUnit.Minute),
                           start=day_open, end=now, feed=DataFeed.IEX)
    raw = data.get_stock_bars(req).data
    return {s: [{"t": b.timestamp.astimezone(NY), "o": b.open, "h": b.high, "l": b.low,
                 "c": b.close, "v": b.volume} for b in raw.get(s, [])] for s in symbols}


def traded_today(tc, day_open):
    from alpaca.trading.enums import QueryOrderStatus
    from alpaca.trading.requests import GetOrdersRequest
    orders = tc.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, after=day_open, limit=50))
    return any(str(o.side).endswith("BUY") or str(o.side) == "buy" for o in orders)


def log(line):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    new = not os.path.exists(LOG)
    with open(LOG, "a") as f:
        if new:
            f.write("# Day-trading log (ORB bot, separate paper account)\n\n")
        f.write(line.rstrip() + "\n")


def today_open(now_ny):
    return now_ny.replace(hour=9, minute=30, second=0, microsecond=0)


def cmd_status(tc, data, _):
    a = tc.get_account()
    out({"ok": True, "equity": float(a.equity), "cash": float(a.cash),
         "daytrade_count_5d": a.daytrade_count,
         "positions": [{"symbol": p.symbol, "qty": float(p.qty), "pl_pct": round(float(p.unrealized_plpc), 4)}
                       for p in tc.get_all_positions()]})


def cmd_scan(tc, data, _):
    now = datetime.now(NY)
    day_open = today_open(now)
    best, plans = pick(fetch_bars(data, WATCHLIST, day_open, now), day_open, now)
    out({"ok": True, "now_ny": now, "best": best, "candidates": plans})


def manage(tc, data, now, day_open, positions):
    for p in positions:
        sym, entry, price = p.symbol, float(p.avg_entry_price), float(p.current_price)
        bars = fetch_bars(data, [sym], day_open, now)[sym]
        rng = opening_range(bars, day_open)
        if rng:
            stop = round((rng[0] + rng[1]) / 2, 2)
        else:  # no range today (e.g. carried over): fall back to -1%
            stop = round(entry * 0.99, 2)
        if stop >= entry:
            stop = round(entry * 0.99, 2)
        target = round(entry + TARGET_R * (entry - stop), 2)
        reason = exit_reason(price, stop, target, now)
        if reason:
            tc.close_position(sym)
            pl = (price / entry - 1) * 100
            log(f"- {now:%Y-%m-%d %H:%M} ET SELL {sym} @ ~{price:.2f} ({reason}); "
                f"entry {entry:.2f}, stop {stop}, target {target}, P/L {pl:+.2f}%")
            out({"ok": True, "action": "sell", "symbol": sym, "reason": reason, "pl_pct": round(pl, 2)})
        else:
            out({"ok": True, "action": "hold", "symbol": sym, "price": price,
                 "stop": stop, "target": target})


def enter(tc, data, now, day_open):
    if not (ENTRY_START <= now.time() <= ENTRY_END):
        out({"ok": True, "action": "none", "why": "outside entry window"})
        return
    if traded_today(tc, day_open):
        out({"ok": True, "action": "none", "why": "already traded today"})
        return
    acct = tc.get_account()
    if int(acct.daytrade_count or 0) >= MAX_DAY_TRADES:
        out({"ok": True, "action": "none", "why": f"{acct.daytrade_count} day trades in last 5 days"})
        return
    best, plans = pick(fetch_bars(data, WATCHLIST, day_open, now), day_open, now)
    if not best:
        out({"ok": True, "action": "none", "why": "no breakout yet"})
        return
    p = plans[best]
    dollars = round(min(float(acct.cash), float(acct.equity) * POSITION_PCT), 2)
    if dollars < 1:
        out({"ok": True, "action": "none", "why": "not enough cash"})
        return
    from alpaca.trading.enums import OrderSide, TimeInForce
    from alpaca.trading.requests import MarketOrderRequest
    order = tc.submit_order(MarketOrderRequest(symbol=best, notional=dollars, side=OrderSide.BUY,
                                               time_in_force=TimeInForce.DAY))
    log(f"\n## {now:%Y-%m-%d} (ET)\n- {now:%H:%M} ET BUY {best} ${dollars:.2f} @ ~{p['entry_est']} "
        f"(OR {p['or_low']}-{p['or_high']}, breakout +{p['breakout_pct']}%, stop {p['stop']}, "
        f"target {p['target']}); other candidates: {', '.join(s for s in plans if s != best) or 'none'}")
    out({"ok": True, "action": "buy", "symbol": best, "notional": dollars, "plan": p,
         "order_id": order.id})


def cmd_run(tc, data, _):
    clock = tc.get_clock()
    if not clock.is_open:
        out({"ok": True, "action": "none", "why": "market closed", "next_open": clock.next_open})
        return
    now = datetime.now(NY)
    day_open = today_open(now)
    positions = tc.get_all_positions()
    if positions:
        manage(tc, data, now, day_open, positions)
    else:
        enter(tc, data, now, day_open)


def main():
    ap = argparse.ArgumentParser(description="Paper-only ORB day-trading bot")
    ap.add_argument("cmd", choices=["run", "status", "scan"])
    args = ap.parse_args()
    tc, data = clients()
    try:
        {"run": cmd_run, "status": cmd_status, "scan": cmd_scan}[args.cmd](tc, data, args)
    except SystemExit:
        raise
    except Exception as e:
        fail(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
