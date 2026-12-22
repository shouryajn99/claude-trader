#!/usr/bin/env python3
"""Rules-only opening-range breakout (ORB) day-trading bot. PAPER ONLY.

Started once each weekday shortly before the US open by GitHub Actions
(.github/workflows/daytrade.yml) and checks every minute inside that one run.
A backup workflow (daytrade-safety.yml) closes anything still open near the close. Uses its OWN Alpaca paper account
(DT_ALPACA_API_KEY / DT_ALPACA_SECRET_KEY), separate from the copy-trading one.

The rule, once per day at most:
  1. Opening range (OR) = high/low of the first 15 minutes (9:30-9:45 ET).
  2. Between 9:50 and 11:30 ET, if no trade yet today, look at the watchlist.
     A stock qualifies if its last COMPLETED 5-minute bar closed above the OR high
     and the stop distance is sensible (0.2%-3% of price).
  3. Buy the strongest breakout with 90% of equity (fractional, market order).
  4. Stop = OR midpoint. Target = 2x the risk above entry.
  5. Sell at the stop, the target, or 15:10 ET, whichever comes first.
     Never hold overnight.

Usage:
  python daytrade.py loop      # the daily job: wait for the open, check every minute
  python daytrade.py run       # one single check (entry or manage)
  python daytrade.py flatten   # backup: close everything if past FLAT_BY
  python daytrade.py status    # account, positions, day-trade count
  python daytrade.py scan      # show today's candidates without trading
"""
import argparse
import json
import os
import sys
import time as _time

import notify
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

# ---- Rules (edit here) ----
WATCHLIST = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD"]
OR_MINUTES = 15
BAR_MINUTES = 5
ENTRY_START = time(9, 50)
ENTRY_END = time(11, 30)
FLAT_BY = time(15, 10)       # keeps the whole day inside GitHub's 6-hour job limit
CHECK_EVERY_S = 60
MAX_WAIT_FOR_OPEN_MIN = 60   # a run started earlier than this before the open just exits
LOOP_HARD_STOP_MIN = 350     # never run longer than this (job limit is 360)
POSITION_PCT = 0.90          # use 90% of equity on the one trade
TARGET_R = 2.0               # target = entry + 2 x risk
MIN_RISK_PCT = 0.002         # stop must be at least 0.2% below entry
MAX_RISK_PCT = 0.03          # ...and at most 3%
MAX_DAY_TRADES = 3           # stay under the pattern-day-trader count (rolling 5 days)
# Filters adopted 2026-12-22 after backtest.py ("F"): better than the plain rule
# in both halves of the past year (+16.3%/-4.1% vs +0.8%/-25.1%), not proven profitable.
MIN_BREAKOUT_PCT = 0.2       # skip tiny breakouts
MAX_BREAKOUT_PCT = 1.0       # skip late, chased breakouts
REGIME_FILTER = True         # trade only if SPY closed above its 20-day average yesterday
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
    breakout = (entry / or_high - 1) * 100
    if breakout < MIN_BREAKOUT_PCT or breakout > MAX_BREAKOUT_PCT:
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


def regime_ok(spy_daily, today):
    """spy_daily: [(date, close)]. True if the last close before today is above its 20-day average."""
    past = [c for d, c in spy_daily if d < today][-20:]
    return len(past) == 20 and past[-1] > sum(past) / 20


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


_REGIME = {}


def regime_today(data, now_ny):
    """Cached once per day. Fails open (True) only if the data can't be fetched."""
    day = now_ny.date()
    if day not in _REGIME:
        try:
            from alpaca.data.enums import DataFeed
            from alpaca.data.requests import StockBarsRequest
            from alpaca.data.timeframe import TimeFrame
            bars = data.get_stock_bars(StockBarsRequest(
                symbol_or_symbols="SPY", timeframe=TimeFrame.Day, feed=DataFeed.IEX,
                start=now_ny - timedelta(days=45), end=today_open(now_ny))).data["SPY"]
            _REGIME[day] = regime_ok([(b.timestamp.astimezone(NY).date(), b.close) for b in bars], day)
        except Exception as e:
            print(f"regime check failed ({e}); not filtering today", flush=True)
            _REGIME[day] = True
    return _REGIME[day]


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
    notify.send("📈 Day bot: " + line.strip().lstrip("#- ").replace("\n", " "))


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
    results = []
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
            results.append({"ok": True, "action": "sell", "symbol": sym, "reason": reason,
                            "pl_pct": round(pl, 2)})
        else:
            results.append({"ok": True, "action": "hold", "symbol": sym, "price": price,
                            "stop": stop, "target": target})
    return results


def enter(tc, data, now, day_open):
    if not (ENTRY_START <= now.time() <= ENTRY_END):
        return {"ok": True, "action": "none", "why": "outside entry window"}
    if traded_today(tc, day_open):
        return {"ok": True, "action": "none", "why": "already traded today"}
    if REGIME_FILTER and not regime_today(data, now):
        return {"ok": True, "action": "none", "why": "SPY below its 20-day average, sitting out today"}
    acct = tc.get_account()
    if int(acct.daytrade_count or 0) >= MAX_DAY_TRADES:
        return {"ok": True, "action": "none", "why": f"{acct.daytrade_count} day trades in last 5 days"}
    best, plans = pick(fetch_bars(data, WATCHLIST, day_open, now), day_open, now)
    if not best:
        return {"ok": True, "action": "none", "why": "no breakout yet"}
    p = plans[best]
    dollars = round(min(float(acct.cash), float(acct.equity) * POSITION_PCT), 2)
    if dollars < 1:
        return {"ok": True, "action": "none", "why": "not enough cash"}
    from alpaca.trading.enums import OrderSide, TimeInForce
    from alpaca.trading.requests import MarketOrderRequest
    order = tc.submit_order(MarketOrderRequest(symbol=best, notional=dollars, side=OrderSide.BUY,
                                               time_in_force=TimeInForce.DAY))
    log(f"\n## {now:%Y-%m-%d} (ET)\n- {now:%H:%M} ET BUY {best} ${dollars:.2f} @ ~{p['entry_est']} "
        f"(OR {p['or_low']}-{p['or_high']}, breakout +{p['breakout_pct']}%, stop {p['stop']}, "
        f"target {p['target']}); other candidates: {', '.join(s for s in plans if s != best) or 'none'}")
    return {"ok": True, "action": "buy", "symbol": best, "notional": dollars, "plan": p,
            "order_id": order.id}


def cmd_run(tc, data, _):
    clock = tc.get_clock()
    if not clock.is_open:
        out({"ok": True, "action": "none", "why": "market closed", "next_open": clock.next_open})
        return
    now = datetime.now(NY)
    day_open = today_open(now)
    positions = tc.get_all_positions()
    out(manage(tc, data, now, day_open, positions) if positions else enter(tc, data, now, day_open))


def cmd_loop(tc, data, _):
    started = datetime.now(NY)
    clock = tc.get_clock()
    if not clock.is_open:
        wait = (clock.next_open - datetime.now(clock.next_open.tzinfo)).total_seconds()
        if wait > MAX_WAIT_FOR_OPEN_MIN * 60:
            out({"ok": True, "action": "none", "why": "too early, a later run will start the day",
                 "next_open": clock.next_open})
            return
        print(f"waiting {wait/60:.1f} min for the open", flush=True)
        _time.sleep(max(0, wait) + 5)
    hard_stop = started + timedelta(minutes=LOOP_HARD_STOP_MIN)
    last_note = None
    bought = False
    while True:
        now = datetime.now(NY)
        if now >= hard_stop or now.time() >= time(15, 55):
            for p in tc.get_all_positions():   # never leave a position behind
                tc.close_position(p.symbol)
                log(f"- {now:%Y-%m-%d %H:%M} ET SELL {p.symbol} @ ~{float(p.current_price):.2f} "
                    f"(time limit); entry {float(p.avg_entry_price):.2f}, "
                    f"P/L {float(p.unrealized_plpc)*100:+.2f}%")
            print("loop: time limit reached", flush=True)
            break
        day_open = today_open(now)
        try:
            positions = tc.get_all_positions()
            if positions:
                res = manage(tc, data, now, day_open, positions)
                if any(r["action"] == "sell" for r in res):
                    out(res)
                    break          # one trade a day: done
                note = f"holding {', '.join(r['symbol'] for r in res)}"
            else:
                if now.time() > ENTRY_END and not bought:
                    print("loop: entry window over, no trade today", flush=True)
                    notify.send(f"📈 Day bot: no breakout today ({now:%Y-%m-%d}), no trade.")
                    break
                res = enter(tc, data, now, day_open)
                if res["action"] == "buy":
                    out(res)
                    bought = True
                elif res["why"] == "already traded today" and bought:
                    note = "waiting for the buy to show as a position"
                    res = None
                elif res["why"].startswith("SPY below"):
                    out(res)
                    notify.send(f"📈 Day bot: SPY below its 20-day average, sitting out {now:%Y-%m-%d}.")
                    break
                elif res["why"] == "already traded today":
                    out(res)
                    break
                if res is not None:
                    note = res.get("why", res["action"])
        except Exception as e:   # one bad minute (API hiccup) must not kill the day
            note = f"error: {type(e).__name__}: {e}"
        if note != last_note or now.minute % 15 == 0:
            print(f"{now:%H:%M} ET {note}", flush=True)
            last_note = note
        _time.sleep(CHECK_EVERY_S)


def cmd_flatten(tc, data, _):
    clock = tc.get_clock()
    now = datetime.now(NY)
    if not clock.is_open or now.time() < FLAT_BY:
        out({"ok": True, "action": "none", "why": "market closed or before FLAT_BY"})
        return
    sold = []
    for p in tc.get_all_positions():
        tc.close_position(p.symbol)
        log(f"- {now:%Y-%m-%d %H:%M} ET SELL {p.symbol} @ ~{float(p.current_price):.2f} "
            f"(backup flatten); entry {float(p.avg_entry_price):.2f}, P/L {float(p.unrealized_plpc)*100:+.2f}%")
        sold.append(p.symbol)
    out({"ok": True, "action": "flatten", "sold": sold})


def main():
    ap = argparse.ArgumentParser(description="Paper-only ORB day-trading bot")
    ap.add_argument("cmd", choices=["run", "loop", "flatten", "status", "scan"])
    args = ap.parse_args()
    tc, data = clients()
    try:
        {"run": cmd_run, "loop": cmd_loop, "flatten": cmd_flatten,
         "status": cmd_status, "scan": cmd_scan}[args.cmd](tc, data, args)
    except SystemExit:
        raise
    except Exception as e:
        fail(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
