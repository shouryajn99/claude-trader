#!/usr/bin/env python3
"""Monthly ETF trend-following. PAPER ONLY. Uses the old day-trading account (DT_ secrets).

Rule (fixed 2026-12-26, before any backtest was run):
  1. At each month's last close, rank SPY, QQQ, VEA, GLD, TLT by 12-month total return.
  2. Hold the top two, half each.
  3. Any of the two that returned no more than T-bills (BIL) over those 12 months is
     replaced by BIL.
  4. Trade on the first trading day of the next month, then leave it alone.

Usage:
  python trend.py status       # account, holdings and what the rule wants
  python trend.py rebalance    # trade towards the targets; safe to run repeatedly
"""
import json
import os
import sys
import time as _time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import notify

NY = ZoneInfo("America/New_York")
RISKY = ["SPY", "QQQ", "VEA", "GLD", "TLT"]
CASH = "BIL"
MONTHS = 12
TOP = 2
BAND = 0.05          # ignore differences smaller than 5% of the account
CASH_BUFFER = 0.01
LIVE = False         # FAILED its pass mark on 2026-12-26 (+9.1%/yr vs SPY +12.1%): do not switch on
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory", "trend-log.md")


# ---------- pure logic, shared with trend_backtest.py ----------

def month_ends(dates, before):
    """Last trading date of every month that finished before `before`'s month."""
    last = {}
    for d in sorted(dates):
        if (d.year, d.month) < (before.year, before.month):
            last[(d.year, d.month)] = d
    return [last[k] for k in sorted(last)]


def momentum(closes, ends, i, months=MONTHS):
    """{symbol: total return} over the `months` months up to month-end i."""
    a, b = ends[i - months], ends[i]
    return {s: c[b] / c[a] - 1 for s, c in closes.items()}


def targets(mom, risky=RISKY):
    """{symbol: weight} from 12-month returns."""
    out = {}
    for s in sorted(risky, key=lambda x: -mom[x])[:TOP]:
        s = s if mom[s] > mom[CASH] else CASH
        out[s] = out.get(s, 0) + 1 / TOP
    return out


def orders_needed(want, held, equity):
    """(sell-all list, {symbol: $ to trim}, {symbol: $ to buy}), ignoring small gaps."""
    close = [s for s in held if s not in want]
    trim, buy = {}, {}
    for s, w in want.items():
        gap = w * equity * (1 - CASH_BUFFER) - held.get(s, 0)
        if abs(gap) > BAND * equity:
            (buy if gap > 0 else trim)[s] = round(abs(gap), 2)
    return close, trim, buy


# ---------- Alpaca ----------

def fail(msg):
    print(json.dumps({"ok": False, "error": msg}))
    sys.exit(1)


def clients():
    key, sec = os.environ.get("DT_ALPACA_API_KEY"), os.environ.get("DT_ALPACA_SECRET_KEY")
    if not key or not sec:
        fail("Set DT_ALPACA_API_KEY and DT_ALPACA_SECRET_KEY.")
    if os.environ.get("ALPACA_PAPER", "true").lower() != "true":
        fail("Refusing to run: ALPACA_PAPER must be 'true'. This bot is paper-only.")
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.trading.client import TradingClient
    return TradingClient(key, sec, paper=True), StockHistoricalDataClient(key, sec)


def current_targets(data, now):
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    raw = data.get_stock_bars(StockBarsRequest(
        symbol_or_symbols=RISKY + [CASH], timeframe=TimeFrame.Day, adjustment=Adjustment.ALL,
        feed=DataFeed.SIP, start=now - timedelta(days=430), end=now - timedelta(hours=1))).data
    closes = {s: {b.timestamp.astimezone(NY).date(): b.close for b in raw[s]} for s in RISKY + [CASH]}
    common = set.intersection(*(set(c) for c in closes.values()))
    ends = month_ends(common, now.date())
    if len(ends) < MONTHS + 1 or (now.date() - ends[-1]).days > 35:
        fail(f"Not enough price history ({len(ends)} month-ends, latest {ends[-1] if ends else None}).")
    mom = momentum(closes, ends, len(ends) - 1)
    return targets(mom), mom, ends[-1]


def wait_filled(tc, order, seconds=60):
    for _ in range(seconds // 2):
        order = tc.get_order_by_id(order.id)
        if str(getattr(order.status, "value", order.status)) == "filled":
            return order
        _time.sleep(2)
    fail_msg = f"{order.symbol} order not filled after {seconds}s; the next run continues"
    notify.send("⚠️ Trend bot: " + fail_msg)
    fail(fail_msg)


def held_values(tc):
    return {p.symbol: float(p.market_value) for p in tc.get_all_positions()}


def cmd_status(tc, data):
    want, mom, asof = current_targets(data, datetime.now(NY))
    print(json.dumps({"ok": True, "live": LIVE, "equity": float(tc.get_account().equity), "held": held_values(tc),
                      "targets": want, "as_of": str(asof),
                      "returns_12m": {s: round(r, 4) for s, r in mom.items()}}, indent=2))


def cmd_rebalance(tc, data):
    from alpaca.trading.enums import OrderSide, QueryOrderStatus, TimeInForce
    from alpaca.trading.requests import GetOrdersRequest, MarketOrderRequest
    if not LIVE:
        print("not live: nothing traded")
        return
    if not tc.get_clock().is_open:
        print("market closed: nothing traded")
        return
    if tc.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN)):
        fail("Orders are still open; trying again at the next run.")
    want, mom, asof = current_targets(data, datetime.now(NY))
    equity = float(tc.get_account().equity)
    close, trim, buy = orders_needed(want, held_values(tc), equity)
    if not (close or trim or buy):
        print(f"already at targets {want}")
        return

    def market(sym, dollars, side):
        return wait_filled(tc, tc.submit_order(MarketOrderRequest(
            symbol=sym, notional=dollars, side=side, time_in_force=TimeInForce.DAY)))

    done = []
    for s in close:
        o = wait_filled(tc, tc.close_position(s))
        done.append(f"sold all {s} @ {float(o.filled_avg_price):.2f}")
    for s, d in trim.items():
        market(s, d, OrderSide.SELL)
        done.append(f"trimmed {s} by ${d:.2f}")
    for s, d in buy.items():
        d = round(min(d, float(tc.get_account().cash)), 2)
        if d >= 1:
            o = market(s, d, OrderSide.BUY)
            done.append(f"bought ${d:.2f} {s} @ {float(o.filled_avg_price):.2f}")
    line = (f"- {datetime.now(NY):%Y-%m-%d} ET, signal {asof}, account ${equity:.2f}: {'; '.join(done)}. 12-month returns: "
            + ", ".join(f"{s} {r*100:+.1f}%" for s, r in sorted(mom.items(), key=lambda x: -x[1])))
    new = not os.path.exists(LOG)
    with open(LOG, "a") as f:
        f.write(("# ETF trend log (paper, rebalanced monthly)\n\n" if new else "") + line + "\n")
    notify.send("🧭 Trend bot " + line[2:])
    print(line)


if __name__ == "__main__":
    cmds = {"status": cmd_status, "rebalance": cmd_rebalance}
    if len(sys.argv) != 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]](*clients())
