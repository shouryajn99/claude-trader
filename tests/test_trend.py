import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daytrade, trend as T, trend_backtest as B

def test_targets():
    m = {"SPY": .2, "QQQ": .3, "VEA": .01, "GLD": .1, "TLT": -.1, "BIL": .04}
    assert T.targets(m) == {"QQQ": .5, "SPY": .5}
    assert T.targets({**m, "SPY": .02, "GLD": .03}) == {"QQQ": .5, "BIL": .5}
    assert T.targets({**m, "SPY": -.2, "QQQ": -.3, "GLD": 0}) == {"BIL": 1.0}

def test_month_ends_skip_unfinished_month():
    ds = [date(2026, 11, 27), date(2026, 11, 30), date(2026, 12, 31), date(2027, 1, 4)]
    assert T.month_ends(ds, date(2027, 1, 4)) == [date(2026, 11, 30), date(2026, 12, 31)]

def test_orders_and_repeat_run_does_nothing():
    want = {"QQQ": .5, "GLD": .5}
    c, t, b = T.orders_needed(want, {"SPY": 100, "QQQ": 100}, 200)
    assert c == ["SPY"] and not t and b == {"GLD": 99.0}
    assert T.orders_needed(want, {"QQQ": 99, "GLD": 99}, 200) == ([], {}, {})
    assert T.orders_needed(want, {"QQQ": 130, "GLD": 70}, 200)[1:] == ({"QQQ": 31.0}, {"GLD": 29.0})

def test_backtest_has_no_lookahead():
    # Flat for 13 months, then QQQ doubles on the trade day itself: that jump must not be earned.
    ds = [date(2020, 1, 1) + timedelta(days=i) for i in range(425)]
    closes = {s: {d: 100.0 for d in ds} for s in T.RISKY + [T.CASH]}
    for i, d in enumerate(ds):
        closes["QQQ"][d] = 101.0 if date(2020, 12, 1) <= d < date(2021, 2, 1) else 202.0 if d >= date(2021, 2, 1) else 100.0
    curve, trades = B.simulate(closes)
    assert min(trades) == date(2021, 2, 1) and trades[date(2021, 2, 1)] == {"QQQ": .5, "BIL": .5}
    assert max(curve.values()) <= 1.0

def test_pass_mark():
    spy = {"cagr": .10, "dd": -.5}
    assert B.passes({"cagr": .11, "dd": -.6}, spy) and B.passes({"cagr": .095, "dd": -.3}, spy)
    assert not B.passes({"cagr": .08, "dd": -.1}, spy) and not B.passes({"cagr": .095, "dd": -.4}, spy)

def test_day_bot_is_paused():
    assert daytrade.PAUSED
