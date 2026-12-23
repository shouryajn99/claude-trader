"""Offline tests with a fake broker. Run: python -m unittest discover tests"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backtest
import daytrade as dt
import trade

NY = dt.NY


class FakeClock:
    now = None

    @classmethod
    def sleep(cls, seconds):
        cls.now += timedelta(seconds=seconds)


class FakeDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FakeClock.now


class Broker:
    """Orders sent while the market is shut stay unfilled, as on Alpaca."""

    def __init__(self, close=time(16, 0), held=(), pl=0.003, traded=False, broken=()):
        self.close, self.held, self.pl, self.broken = close, list(held), pl, set(broken)
        self.orders = [self._order("AMD", "buy", "filled")] if traded else []

    def _order(self, sym, side, status, notional=None, coid="tradepy-x"):
        return NS(id=f"{sym}-{side}-{id(object())}", symbol=sym, side=side, status=status,
                  notional=notional, qty=None, filled_avg_price=101.0, client_order_id=coid)

    def get_clock(self):
        n = FakeClock.now
        return NS(is_open=time(9, 30) <= n.time() < self.close,
                  next_open=n.replace(hour=9, minute=30, second=0),
                  next_close=n.replace(hour=self.close.hour, minute=self.close.minute, second=0))

    def get_account(self):
        return NS(equity=200, cash=200, buying_power=200, status="ACTIVE")

    def get_all_positions(self):
        return [NS(symbol=s, qty=.3, avg_entry_price=100.5, current_price=100.8, market_value=30,
                   unrealized_plpc=self.pl) for s in self.held]

    def get_orders(self, req):
        if str(getattr(req.status, "value", req.status)) == "open":
            return [o for o in self.orders if o.status == "accepted"]
        return self.orders

    def get_order_by_id(self, oid):
        return next(o for o in self.orders if o.id == oid)

    def submit_order(self, req):
        o = self._order(req.symbol, "buy", "filled" if self.get_clock().is_open else "accepted",
                        req.notional, req.client_order_id)
        self.orders.append(o)
        if o.status == "filled":
            self.held.append(req.symbol)
        return o

    def close_position(self, sym):
        if sym in self.broken:
            raise RuntimeError("rejected")
        is_open = self.get_clock().is_open
        o = self._order(sym, "sell", "filled" if is_open else "accepted")
        self.orders.append(o)
        if is_open:
            self.held.remove(sym)
        return o


def flat_bars(data, symbols, day_open, now):
    return {s: [{"t": day_open + timedelta(minutes=5 * i), "o": 100, "h": 101, "l": 99, "c": 100, "v": 1}
                for i in range(3)] for s in symbols}


class Base(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = os.path.join(self.tmp.name, "log.md")
        for p in (mock.patch.object(dt, "datetime", FakeDatetime),
                  mock.patch.object(dt, "_time", NS(sleep=FakeClock.sleep)),
                  mock.patch.object(dt, "LOG", self.log),
                  mock.patch.object(dt, "fetch_bars", flat_bars),
                  mock.patch.object(dt, "regime_today", lambda d, n: True),
                  mock.patch.object(dt.notify, "send", self.sent.append)):
            p.start()
            self.addCleanup(p.stop)

    def at(self, h, m, day=22):
        FakeClock.now = datetime(2026, 12, day, h, m, tzinfo=NY)

    def call(self, fn, broker, args=None):
        """Run a command; returns its exit code."""
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                fn(broker, None, None) if fn.__module__ == "daytrade" else fn(broker, args)
            except SystemExit as e:
                return e.code
        return 0

    def logged(self):
        if not os.path.exists(self.log):
            return ""
        with open(self.log) as f:
            return f.read()


class DayBot(Base):
    def test_early_close_sells_before_the_market_shuts(self):
        self.at(9, 31, 24)
        b = Broker(close=time(13, 0), held=["AMD"], traded=True)
        self.call(dt.cmd_loop, b)
        self.assertEqual(b.held, [])
        self.assertIn("12:40 ET SELL AMD", self.logged())

    def test_early_close_backup(self):
        self.at(12, 45, 24)
        b = Broker(close=time(13, 0), held=["AMD"], traded=True)
        self.call(dt.cmd_flatten, b)
        self.assertEqual(b.held, [])

    def test_normal_day_hands_over_then_sells_at_1510(self):
        self.at(8, 45)
        b = Broker(held=["AMD"], traded=True)
        self.call(dt.cmd_loop, b)
        self.assertEqual((b.held, self.logged()), (["AMD"], ""))
        self.assertLess(FakeClock.now.time(), time(15, 10))
        self.call(dt.cmd_loop, b)
        self.assertEqual(b.held, [])
        self.assertIn("15:10 ET SELL AMD", self.logged())

    def test_unfilled_sale_is_not_logged_as_sold(self):
        self.at(15, 10)
        b = Broker(held=["AMD"], traded=True)
        b.close_position = lambda s: b.orders.append(b._order(s, "sell", "accepted")) or b.orders[-1]
        self.assertEqual(self.call(dt.cmd_loop, b), 1)
        self.assertNotIn("SELL AMD", self.logged())
        self.assertEqual(self.logged().count("NOT filled"), 1)
        self.assertEqual(sum(o.side == "sell" for o in b.orders), 1)

    def test_queued_run_after_a_trade_is_silent(self):
        self.at(14, 50)
        self.call(dt.cmd_loop, Broker(traded=True))
        self.assertEqual(self.sent, [])

    def test_no_trade_day_reported_once(self):
        b = Broker()
        self.at(9, 31)
        self.call(dt.cmd_loop, b)
        self.call(dt.cmd_loop, b)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("no qualifying breakout", self.sent[0])

    def test_buys_once_then_sells(self):
        self.at(9, 31)
        b = Broker()
        plan = {"entry_est": 101, "or_low": 99, "or_high": 100.5, "breakout_pct": .5, "stop": 99.7, "target": 103}
        b.submit = b.submit_order
        def submit(req):
            req.client_order_id = "x"
            return b.submit(req)
        b.submit_order = submit
        with mock.patch.object(dt, "pick", lambda *a: ("AMD", {"AMD": plan})):
            self.call(dt.cmd_loop, b)
            self.call(dt.cmd_loop, b)
        self.assertEqual([o.side for o in b.orders], ["buy", "sell"])


class CopyBot(Base):
    def buy(self, b, sym, usd):
        return self.call(trade.cmd_buy, b, NS(symbol=sym, dollars=usd))

    def test_pending_buys_count_towards_limits(self):
        self.at(0, 30)
        b = Broker()
        self.assertEqual(self.buy(b, "NVDA", 40), 0)
        self.assertEqual(self.buy(b, "NVDA", 40), 1)          # 20% per stock
        for s in ("A", "B", "C", "D"):
            self.assertEqual(self.buy(b, s, 30), 0)
        self.assertEqual(self.buy(b, "E", 5), 1)              # 5 stocks
        self.assertEqual(self.buy(Broker(held=["A"]), "B", 40), 0)

    def test_stops_do_nothing_while_closed(self):
        self.at(16, 4)
        b = Broker(held=["A"], pl=-.1)
        self.assertEqual(self.call(trade.cmd_check_stops, b), 0)
        self.assertEqual(b.orders, [])

    def test_one_failed_stop_does_not_block_the_rest(self):
        self.at(11, 0)
        b = Broker(held=["A", "B"], pl=-.1, broken=["A"])
        self.assertEqual(self.call(trade.cmd_check_stops, b), 1)
        self.assertEqual(b.held, ["A"])

    def test_limit_check_flags_orders_made_elsewhere(self):
        self.at(11, 0)
        b = Broker(held=["A"])
        self.assertEqual(self.call(trade.cmd_check_limits, b), 0)
        self.assertEqual(self.sent, [])
        b.orders.append(b._order("A", "buy", "filled", 40, "copy-2026-12-22-A"))
        self.call(trade.cmd_check_limits, b)
        self.assertEqual(len(self.sent), 1)


class Backtest(unittest.TestCase):
    def test_exit_time_matches_the_bot(self):
        day = date(2026, 12, 24)
        t0 = datetime.combine(day, time(9, 30), NY)
        bars = [{"t": t0 + timedelta(minutes=5 * i), "o": 100, "h": 100.2, "l": 99.9, "c": 100} for i in range(78)]
        bars[0].update(h=100.5, l=99.5)
        for i, b in enumerate(bars[4:], 4):
            b.update(o=101, h=101.1, l=100.9, c=101 + i / 1000)
        for close, last in ((time(16, 0), time(15, 5)), (time(13, 0), time(12, 35))):
            t = backtest.day_trade({"X": bars}, day, .2, 1.0, close)
            self.assertAlmostEqual(t["exit"], next(b["c"] for b in bars if b["t"].time() == last))


if __name__ == "__main__":
    unittest.main()
