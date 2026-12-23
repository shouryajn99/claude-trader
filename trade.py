#!/usr/bin/env python3
"""Alpaca helper for the Claude trading agent. PAPER TRADING ONLY.

The hard risk rules live here in code, so they hold even if the agent
misjudges something. Every command prints JSON.

Usage:
  python trade.py account            # cash, equity, buying power
  python trade.py positions          # open positions with P/L %
  python trade.py clock              # is the market open?
  python trade.py orders             # open orders
  python trade.py buy NVDA 10        # buy $10 of NVDA (fractional)
  python trade.py sell NVDA          # close the whole NVDA position
  python trade.py check-stops        # sell anything at -8% or +15%
  python trade.py quote SPY          # latest price of a ticker
  python trade.py check-limits       # alert on orders or positions that broke the rules
"""
import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import notify
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, QueryOrderStatus, TimeInForce
from alpaca.trading.requests import GetOrdersRequest, MarketOrderRequest

# ---- Hard rules (edit here, not just in CLAUDE.md) ----
MAX_POSITION_PCT = 0.20   # max 20% of equity in one stock
MAX_POSITIONS = 5         # max number of different stocks held
MIN_ORDER_USD = 1.00      # Alpaca's minimum for fractional orders
STOP_LOSS_PCT = -0.08     # sell if down 8%
TAKE_PROFIT_PCT = 0.15    # sell if up 15%
ORDER_PREFIX = "tradepy-"  # tags our buys, so check-limits can spot ones made elsewhere


def out(data):
    print(json.dumps(data, indent=2, default=str))


def fail(msg):
    out({"ok": False, "error": msg})
    sys.exit(1)


def get_client():
    key = os.environ.get("ALPACA_API_KEY")
    secret = os.environ.get("ALPACA_SECRET_KEY")
    if not key or not secret:
        fail("Set ALPACA_API_KEY and ALPACA_SECRET_KEY environment variables.")
    if os.environ.get("ALPACA_PAPER", "true").lower() != "true":
        fail("Refusing to run: ALPACA_PAPER must be 'true'. This bot is paper-only.")
    return TradingClient(key, secret, paper=True)


def cmd_account(c, _):
    a = c.get_account()
    out({"ok": True, "cash": float(a.cash), "equity": float(a.equity),
         "buying_power": float(a.buying_power), "status": str(a.status)})


def position_rows(c):
    rows = []
    for p in c.get_all_positions():
        rows.append({"symbol": p.symbol, "qty": float(p.qty),
                     "market_value": float(p.market_value),
                     "avg_entry": float(p.avg_entry_price),
                     "current": float(p.current_price),
                     "pl_pct": round(float(p.unrealized_plpc), 4)})
    return rows


def cmd_positions(c, _):
    out({"ok": True, "positions": position_rows(c)})


def cmd_clock(c, _):
    k = c.get_clock()
    out({"ok": True, "is_open": k.is_open, "next_open": k.next_open,
         "next_close": k.next_close})


def cmd_orders(c, _):
    orders = c.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN))
    out({"ok": True, "orders": [{"symbol": o.symbol, "side": str(o.side),
         "notional": o.notional, "qty": o.qty, "status": str(o.status)} for o in orders]})


def open_orders(c):
    """Every order not yet filled or cancelled. Orders placed while the market
    is shut wait here, invisible in positions and cash until the next open."""
    return c.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500))


def is_side(order, side):
    return str(getattr(order.side, "value", order.side)).lower() == side


def pending_buys(orders):
    """{symbol: dollars} still waiting to fill. Refuses to guess at unknown sizes."""
    pending = {}
    for o in orders:
        if not is_side(o, "buy"):
            continue
        if o.notional is None:
            fail(f"Open {o.symbol} buy has no dollar size, so the limits can't be checked. "
                 "Wait for it to fill or cancel it first.")
        pending[o.symbol] = pending.get(o.symbol, 0.0) + float(o.notional)
    return pending


def cmd_buy(c, args):
    symbol = args.symbol.upper()
    dollars = round(float(args.dollars), 2)
    acct = c.get_account()
    equity, cash = float(acct.equity), float(acct.cash)
    # Orders first, positions second: a fill in between is then counted twice, never missed.
    pending = pending_buys(open_orders(c))
    held = {p["symbol"]: p for p in position_rows(c)}
    cash -= sum(pending.values())

    if dollars < MIN_ORDER_USD:
        fail(f"Order must be at least ${MIN_ORDER_USD:.2f}.")
    if dollars > cash:
        fail(f"Not enough cash: ${cash:.2f} available after pending buys. No margin allowed.")
    already = held.get(symbol, {}).get("market_value", 0.0) + pending.get(symbol, 0.0)
    if already + dollars > equity * MAX_POSITION_PCT:
        fail(f"Would put more than {MAX_POSITION_PCT:.0%} of equity "
             f"(${equity * MAX_POSITION_PCT:.2f}) in {symbol}.")
    taken = set(held) | set(pending)
    if symbol not in taken and len(taken) >= MAX_POSITIONS:
        fail(f"Already holding or buying {MAX_POSITIONS} stocks. Sell one first.")

    order = c.submit_order(MarketOrderRequest(
        symbol=symbol, notional=dollars, side=OrderSide.BUY,
        time_in_force=TimeInForce.DAY,
        client_order_id=f"{ORDER_PREFIX}{symbol}-{uuid.uuid4().hex[:12]}"))
    notify.send(f"🏛️ Copy bot: BUY {symbol} ${dollars:.2f} ({order.status})")
    out({"ok": True, "action": "buy", "symbol": symbol, "notional": dollars,
         "order_id": order.id, "status": str(order.status)})


def cmd_sell(c, args):
    symbol = args.symbol.upper()
    held = {p["symbol"] for p in position_rows(c)}
    if symbol not in held:
        fail(f"No {symbol} position to sell. Short selling is not allowed.")
    order = c.close_position(symbol)
    notify.send(f"🏛️ Copy bot: SELL {symbol} (manual)")
    out({"ok": True, "action": "sell", "symbol": symbol,
         "order_id": order.id, "status": str(order.status)})


def cmd_quote(c, args):
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockLatestTradeRequest
    d = StockHistoricalDataClient(os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"])
    sym = args.symbol.upper()
    t = d.get_stock_latest_trade(StockLatestTradeRequest(symbol_or_symbols=sym))[sym]
    out({"ok": True, "symbol": sym, "price": float(t.price), "time": t.timestamp})


def cmd_check_stops(c, _):
    # A sale sent while the market is shut waits for the next open at an unknown
    # price, so only act on live prices.
    if not c.get_clock().is_open:
        out({"ok": True, "sold": [], "why": "market closed, nothing checked"})
        return
    selling = {o.symbol for o in open_orders(c) if is_side(o, "sell")}
    sold, failed = [], []
    for p in position_rows(c):
        if STOP_LOSS_PCT < p["pl_pct"] < TAKE_PROFIT_PCT or p["symbol"] in selling:
            continue
        reason = "stop-loss" if p["pl_pct"] <= STOP_LOSS_PCT else "take-profit"
        try:
            c.close_position(p["symbol"])
        except Exception as e:   # one bad sale must not block the others
            failed.append({"symbol": p["symbol"], "error": f"{type(e).__name__}: {e}"})
            notify.send(f"⚠️ Copy bot: {reason} sale of {p['symbol']} FAILED, still held ({e})")
            continue
        sold.append({"symbol": p["symbol"], "pl_pct": p["pl_pct"], "reason": reason})
        notify.send(f"🏛️ Copy bot: SOLD {p['symbol']} ({reason}) at ~{p['pl_pct']*100:+.1f}%")
    out({"ok": not failed, "sold": sold, "failed": failed})
    if failed:
        sys.exit(1)   # makes the workflow go red


def cmd_check_limits(c, _):
    """Orders sent straight to Alpaca (connector, website) skip the checks in
    cmd_buy. This can't block them, but it makes sure they don't go unnoticed."""
    # Runs once per weekday: look back to the previous one, plus slack for late starts.
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=78 if now.weekday() == 0 else 30)
    recent = c.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, after=since, limit=500))
    problems = [f"{o.symbol} buy was not placed through trade.py" for o in recent
                if is_side(o, "buy") and not str(o.client_order_id).startswith(ORDER_PREFIX)]
    acct, rows = c.get_account(), position_rows(c)
    if float(acct.cash) < 0:
        problems.append(f"cash is negative (${float(acct.cash):.2f}): margin in use")
    if len(rows) > MAX_POSITIONS:
        problems.append(f"{len(rows)} stocks held, limit is {MAX_POSITIONS}")
    for p in rows:
        if p["qty"] < 0:
            problems.append(f"{p['symbol']} is a short position")
        # Measured at cost: a winner growing past 20% is not a breach.
        elif p["qty"] * p["avg_entry"] > float(acct.equity) * MAX_POSITION_PCT * 1.1:
            problems.append(f"{p['symbol']} cost more than {MAX_POSITION_PCT:.0%} of equity")
    if problems:
        notify.send("⚠️ Copy bot limits: " + "; ".join(problems))
    out({"ok": not problems, "problems": problems})


def main():
    ap = argparse.ArgumentParser(description="Paper-only Alpaca helper")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("account", "positions", "clock", "orders", "check-stops", "check-limits"):
        sub.add_parser(name)
    b = sub.add_parser("buy")
    b.add_argument("symbol")
    b.add_argument("dollars")
    s = sub.add_parser("sell")
    s.add_argument("symbol")
    q = sub.add_parser("quote")
    q.add_argument("symbol")
    args = ap.parse_args()

    handlers = {"account": cmd_account, "positions": cmd_positions,
                "clock": cmd_clock, "orders": cmd_orders, "buy": cmd_buy,
                "sell": cmd_sell, "quote": cmd_quote, "check-stops": cmd_check_stops,
                "check-limits": cmd_check_limits}
    try:
        handlers[args.cmd](get_client(), args)
    except SystemExit:
        raise
    except Exception as e:  # surface API errors as JSON for the agent
        fail(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
