import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import disclosures as D
import scorecard as S

T = date(2026, 12, 26)

def rep(member, filed, *rows):
    return {"member": member, "filed": filed, "rows": [
        {"ticker": t, "asset_type": k, "type": ty, "date": d, "amount_low": lo, "amount": f"${lo:,} - x"} for t, k, ty, d, lo in rows]}

def by(rows): return {r["ticker"]: r for r in rows}

def test_two_buyers_scores_and_needs_price():
    r = by(D.score(D.flatten([rep("A", "2026-12-22", ("X", "ST", "P", "2026-12-10", 15001)),
                              rep("B", "2026-12-01", ("X", "ST", "P", "2026-11-10", 1001))]), T))["X"]
    assert r["score"] == 4 and r["fresh"] and D.verdict(r) == "check price"
    r["runup"] = 0.05; assert D.verdict(r) == "BUYABLE"
    r["runup"] = 0.30; assert D.verdict(r) == "no: already ran"

def test_sellers_bulk_options_and_same_member_twice():
    bulk = [("B%d" % i, "ST", "P", "2026-12-10", 1001) for i in range(16)]
    r = by(D.score(D.flatten([
        rep("A", "2026-12-22", ("S", "ST", "P", "2026-12-10", 15001), ("O", "OP", "P", "2026-12-10", 15001),
            ("D", "ST", "P", "2026-12-10", 1001), ("D", "ST", "P", "2026-12-11", 1001)),
        rep("C", "2026-12-22", ("S", "ST", "S (partial)", "2026-12-10", 1001)), rep("E", "2026-12-22", *bulk)]), T))
    assert r["S"]["score"] == 0 and "O" not in r
    assert r["D"]["score"] == 1 and len(r["D"]["buyers"]) == 1
    assert r["B1"]["score"] == 0

def test_old_filing_is_not_buyable():
    r = D.score(D.flatten([rep(m, "2026-12-05", ("X", "ST", "P", "2026-12-01", 15001)) for m in "AB"]), T)[0]
    assert r["score"] == 4 and D.verdict(r) == "no: nothing filed in 7 days"

def test_outcome_stop_gap_target_open():
    spy = {"1": (100, 100, 100, 100), "2": (100, 100, 100, 101)}
    assert S.outcome({"1": (100, 101, 99, 100), "2": (90, 91, 89, 90)}, spy, "1")["ret"] == 90 / 100 - 1  # gap below stop
    t = S.outcome({"1": (100, 116, 99, 110)}, spy, "1"); assert t["how"] == "target" and abs(t["ret"] - .15) < 1e-9
    o = S.outcome({"1": (100, 101, 99, 100), "2": (100, 103, 99, 102)}, spy, "1")
    assert o["how"] == "open" and abs(o["excess"] - .01) < 1e-9
    assert S.outcome({"1": (1, 1, 1, 1)}, spy, "3") is None

def test_years_old_trades_and_bulk_buyers_do_not_make_a_signal():
    bulk = [("B%d" % i, "ST", "P", "2026-12-10", 1001) for i in range(16)]
    r = by(D.score(D.flatten([
        rep("Real", "2026-12-05", ("X", "ST", "P", "2026-12-01", 15001), ("B1", "ST", "P", "2026-12-01", 1001)),
        rep("Dump", "2026-12-22", ("X", "ST", "P", "2023-06-29", 1001), ("OLD", "ST", "P", "2023-06-29", 1001)),
        rep("Bulk", "2026-12-22", *bulk)]), T))
    assert "OLD" not in r and r["X"]["buyers"] == ["Real"] and r["X"]["score"] == 2 and not r["X"]["fresh"]
    assert r["B1"]["score"] == 1 and not r["B1"]["fresh"]
