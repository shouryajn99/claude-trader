#!/usr/bin/env python3
"""Rules-only opening-range breakout (ORB) day-trading bot. PAPER ONLY.

Started once each weekday shortly before the US open by GitHub Actions
(.github/workflows/daytrade.yml) and checks every minute inside that one run.
GitHub caps a job at 6 hours, so the workflow runs `loop` in two jobs: if the
first runs out of time it leaves the position alone and the second takes over.
A backup workflow (daytrade-safety.yml) closes anything still open near the close. Uses its OWN Alpaca paper account
(DT_ALPACA_API_KEY / DT_ALPACA_SECRET_KEY), separate from the copy-trading one.

The rule, once per day at most:
  1. Opening range (OR) = high/low of the first 15 minutes (9:30-9:45 ET).
  2. Between 9:50 and 11:30 ET, if no trade yet today, look at the watchlist.
     A stock qualifies if its last COMPLETED 5-minute bar closed above the OR high
     by 0.2%-1.0%, the stop distance is sensible (0.2%-3% of price), and SPY's
     previous close was above its 20-day average.
  3. Buy the strongest breakout with 90% of equity (fractional, market order).
  4. Stop = OR midpoint. Target = 2x the risk above entry.
  5. Sell at the stop, the target, or 15:10 ET, whichever comes first. On early-close
     days the time limit is 20 minutes before the close instead (12:40 ET for 13:00).
     Never hold overnight.

Usage:
  python daytrade.py loop      # the daily job: wait for the open, check every minute
  python daytrade.py run       # one single check (entry or manage)
  python daytrade.py flatten   # backup: close everything if past FLAT_BY
  python daytrade.py status    # account and positions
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

# Paused 2026-12-26: no edge over five years (memory/backtest.md). trend.py now uses this
# account, so `flatten` or `loop` here would sell its holdings. Leave this True.
PAUSED = True

# ---- Rules (edit here) ----
WATCHLIST = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD"]
OR_MINUTES = 15
BAR_MINUTES = 5
ENTRY_START = time(9, 50)
ENTRY_END = time(11, 30)
FLAT_BY = time(15, 10)       # normal days
EARLY_CLOSE_BUFFER_MIN = 20  # ...but always at least this long before the close
FILL_WAIT_S = 30             # how long to wait for a sale to fill before reporting it
CHECK_EVERY_S = 60
MAX_WAIT_FOR_OPEN_MIN = 60   # a run started earlier than this before the open just exits
LOOP_HARD_STOP_MIN = 340     # hand over to the next job after this (job limit is 360)
POSITION_PCT = 0.90          # use 90% of equity on the one trade
TARGET_R = 2.0               # target = entry + 2 x risk
MIN_RISK_PCT = 0.002         # stop must be at least 0.2% below entry
MAX_RISK_PCT = 0.03          # ...and at most 3%
# No cap on day trades: FINRA retired the pattern-day-trader rule on 2026-06-04.
# Filters adopted 2026-12-22 because they did best over the past year (+11.6%). That was
# overfitting: on the four earlier years they lost 11.5% over 572 trades (memory/backtest.md).
# No version of this rule has shown an edge.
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


def flat_by(close_ny):
    """When to be out today: FLAT_BY, or earlier if the market closes early."""
    return min(FLAT_BY, (close_ny - timedelta(minutes=EARLY_CLOSE_BUFFER_MIN)).time())


def exit_reason(price, stop, target, now_ny, flat_time):
    if now_ny.time() >= flat_time:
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
         "positions": [{"symbol": p.symbol, "qty": float(p.qty), "pl_pct": round(float(p.unrealized_plpc), 4)}
                       for p in tc.get_all_positions()]})


def cmd_scan(tc, data, _):
    now = datetime.now(NY)
    day_open = today_open(now)
    best, plans = pick(fetch_bars(data, WATCHLIST, day_open, now), day_open, now)
    out({"ok": True, "now_ny": now, "best": best, "candidates": plans})


def is_side(order, side):
    return str(getattr(order.side, "value", order.side)).lower() == side


def close_and_log(tc, p, now, reason, detail=""):
    """Sell one position and log what really happened. Returns True only once filled."""
    from alpaca.trading.enums import QueryOrderStatus
    from alpaca.trading.requests import GetOrdersRequest
    entry = float(p.avg_entry_price)
    waiting = [o for o in tc.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=50))
               if o.symbol == p.symbol and is_side(o, "sell")]
    order = waiting[0] if waiting else tc.close_position(p.symbol)
    for _ in range(FILL_WAIT_S // 2):
        order = tc.get_order_by_id(order.id)
        if str(getattr(order.status, "value", order.status)) == "filled":
            price = float(order.filled_avg_price)
            log(f"- {now:%Y-%m-%d %H:%M} ET SELL {p.symbol} @ {price:.2f} ({reason}); "
                f"entry {entry:.2f}{detail}, P/L {(price / entry - 1) * 100:+.2f}%")
            return True
        _time.sleep(2)
    if not waiting:   # say it once, not every minute
        log(f"- {now:%Y-%m-%d %H:%M} ET WARNING {p.symbol} sale ({reason}) sent but NOT filled yet, still held")
    return False


def log_no_trade(now, why):
    """One line per day, however many queued runs reach the same conclusion."""
    tag = f"- {now:%Y-%m-%d} no trade:"
    if os.path.exists(LOG):
        with open(LOG) as f:
            if tag in f.read():
                return
    log(f"{tag} {why}")


def manage(tc, data, now, day_open, positions, flat_time):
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
        reason = exit_reason(price, stop, target, now, flat_time)
        if reason:
            filled = close_and_log(tc, p, now, reason, f", stop {stop}, target {target}")
            results.append({"ok": filled, "action": "sell" if filled else "selling",
                            "symbol": sym, "reason": reason})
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
    flat_time = flat_by(clock.next_close.astimezone(NY))
    out(manage(tc, data, now, day_open, positions, flat_time) if positions else enter(tc, data, now, day_open))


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
        clock = tc.get_clock()   # now it is open, next_close is today's close
    close = clock.next_close.astimezone(NY)
    flat_time = flat_by(close)
    print(f"market closes {close:%H:%M} ET, flat by {flat_time:%H:%M} ET", flush=True)
    hard_stop = started + timedelta(minutes=LOOP_HARD_STOP_MIN)
    last_note = None
    bought = False
    while True:
        now = datetime.now(NY)
        if now >= close:
            left = [p.symbol for p in tc.get_all_positions()]
            if left:
                log(f"- {now:%Y-%m-%d %H:%M} ET WARNING market closed while still holding {', '.join(left)}")
                sys.exit(1)
            break
        if now >= hard_stop:
            print("loop: out of time, the next job takes over", flush=True)
            break
        day_open = today_open(now)
        try:
            positions = tc.get_all_positions()
            if positions:
                res = manage(tc, data, now, day_open, positions, flat_time)
                if all(r["action"] == "sell" for r in res):
                    out(res)
                    break          # one trade a day: done
                note = "; ".join(f"{r['action']} {r['symbol']}" for r in res)
            elif traded_today(tc, day_open):
                if not bought:
                    print("loop: already traded today", flush=True)
                    break
                note = "waiting for the buy to show as a position"
                if now.time() > ENTRY_END:   # bought, sold and gone: nothing left to do
                    break
            elif now.time() > ENTRY_END:
                late = started.time() > ENTRY_END
                log_no_trade(now, "the bot started after the entry window" if late else "no qualifying breakout")
                break
            else:
                res = enter(tc, data, now, day_open)
                note = res.get("why", res["action"])
                if res["action"] == "buy":
                    out(res)
                    bought = True
                elif note.startswith("SPY below"):
                    out(res)
                    log_no_trade(now, "SPY below its 20-day average")
                    break
        except Exception as e:   # one bad minute (API hiccup) must not kill the day
            note = f"error: {type(e).__name__}: {e}"
        if note != last_note or now.minute % 15 == 0:
            print(f"{now:%H:%M} ET {note}", flush=True)
            last_note = note
        _time.sleep(CHECK_EVERY_S)


def cmd_flatten(tc, data, _):
    clock = tc.get_clock()
    now = datetime.now(NY)
    if not clock.is_open or now.time() < flat_by(clock.next_close.astimezone(NY)):
        out({"ok": True, "action": "none", "why": "market closed or before the time limit"})
        return
    sold, stuck = [], []
    for p in tc.get_all_positions():
        (sold if close_and_log(tc, p, now, "backup flatten") else stuck).append(p.symbol)
    out({"ok": not stuck, "action": "flatten", "sold": sold, "not_filled": stuck})
    if stuck:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser(description="Paper-only ORB day-trading bot")
    ap.add_argument("cmd", choices=["run", "loop", "flatten", "status", "scan"])
    args = ap.parse_args()
    if PAUSED and args.cmd in ("run", "loop", "flatten"):
        out({"ok": True, "action": "none", "why": "day bot paused; this account belongs to trend.py"})
        return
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
