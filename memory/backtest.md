# ORB backtest — 2021-12-31 to 2026-12-24 (1250 trading days)

Generated 2026-12-26 06:44 ET by backtest.py. 5-min IEX bars, 0.02% cost per side, 90% of equity per trade, one trade a day. SPY buy-and-hold over the same days: +55.8%.

| Variant | Rule | Trades | Win rate | Avg / trade | Total | Max drawdown |
|---|---|---|---|---|---|---|
| A baseline (old live rule) | any breakout above the OR high | 1166 | 41% | -0.02% | -21.3% | -39.5% |
| B min breakout 0.2% | skip tiny breakouts | 1092 | 43% | +0.00% | -3.7% | -27.2% |
| C max breakout 1% | skip late/chased breakouts | 1166 | 41% | -0.03% | -30.5% | -49.1% |
| D min 0.2% + max 1% | B and C together | 1091 | 43% | -0.02% | -20.0% | -30.3% |
| E regime only | trade only if SPY closed above its 20-day average yesterday | 742 | 40% | -0.03% | -19.5% | -31.6% |
| F D + regime (live rule) | B, C and the regime filter | 694 | 44% | +0.00% | -2.0% | -22.4% |

## Robustness: first half (to 2024-06-28) vs second half

A rule that only works in one half was probably luck.

| Variant | 1st half total | 1st half win | 2nd half total | 2nd half win |
|---|---|---|---|---|
| A baseline (old live rule) | +26.7% (579) | 43% | -37.8% (587) | 39% |
| B min breakout 0.2% | +7.8% (542) | 44% | -10.7% (550) | 43% |
| C max breakout 1% | +33.0% (579) | 43% | -47.7% (587) | 39% |
| D min 0.2% + max 1% | +12.3% (541) | 44% | -28.8% (550) | 43% |
| E regime only | +14.6% (357) | 45% | -29.8% (385) | 37% |
| F D + regime (live rule) | -0.2% (337) | 44% | -1.8% (357) | 44% |

## Year by year

F was chosen on 2025-12-22 onward, so only the days before that are a fair test of it.

| Variant | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | Before 2025-12-22 (unseen) |
|---|---|---|---|---|---|---|---|
| A baseline (old live rule) | - | -3.0% (225, 40% won) | +14.3% (234, 44% won) | +3.7% (236, 45% won) | -9.7% (235, 37% won) | -24.2% (236, 39% won) | +6.3% (923, 42% won) |
| B min breakout 0.2% | - | -14.4% (208, 40% won) | +18.0% (221, 46% won) | -5.7% (224, 43% won) | +6.8% (212, 42% won) | -5.3% (227, 45% won) | +3.2% (861, 43% won) |
| C max breakout 1% | - | -3.2% (225, 40% won) | +18.2% (234, 44% won) | +5.7% (236, 45% won) | -23.2% (235, 37% won) | -25.1% (236, 39% won) | -5.0% (923, 41% won) |
| D min 0.2% + max 1% | - | -16.0% (208, 40% won) | +24.4% (221, 47% won) | -4.8% (223, 43% won) | -9.4% (212, 41% won) | -11.2% (227, 44% won) | -8.5% (860, 43% won) |
| E regime only | - | -4.7% (96, 40% won) | +6.9% (161, 44% won) | +6.3% (189, 46% won) | -18.2% (171, 35% won) | -9.1% (125, 36% won) | -9.3% (610, 41% won) |
| F D + regime (live rule) | - | -17.9% (91, 35% won) | +13.1% (151, 48% won) | -2.0% (182, 43% won) | -4.2% (152, 43% won) | +12.4% (118, 47% won) | -11.5% (572, 43% won) |

## Exit reasons (baseline)

- close: 367
- stop: 540
- stop (gap): 33
- target: 226

## Last 15 baseline trades

| Day | Stock | Breakout | Exit | Return |
|---|---|---|---|---|
| 2026-12-02 | AMD | +0.58% | stop | -1.62% |
| 2026-12-03 | TSLA | +0.53% | close | -0.15% |
| 2026-12-07 | AMD | +0.09% | close | -0.55% |
| 2026-12-08 | AMZN | +0.34% | stop | -1.23% |
| 2026-12-09 | SPY | +0.03% | stop | -0.35% |
| 2026-12-10 | TSLA | +0.11% | stop | -1.44% |
| 2026-12-11 | AMD | +0.02% | stop | -1.13% |
| 2026-12-14 | AMD | +0.40% | stop | -2.20% |
| 2026-12-16 | AAPL | +0.02% | stop | -0.63% |
| 2026-12-17 | META | +0.97% | close | -0.68% |
| 2026-12-18 | TSLA | +1.10% | close | -0.67% |
| 2026-12-21 | META | +0.00% | stop | -0.69% |
| 2026-12-22 | NVDA | +0.10% | stop | -0.98% |
| 2026-12-23 | QQQ | +0.01% | close | +0.39% |
| 2026-12-24 | NVDA | +0.59% | close | -0.86% |
