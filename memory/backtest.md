# ORB backtest — 2025-12-22 to 2026-12-18 (250 trading days)

Generated 2026-12-22 00:57 ET by backtest.py. 5-min IEX bars, 0.02% cost per side, 90% of equity per trade, one trade a day. SPY buy-and-hold over the same days: +6.2%.

| Variant | Rule | Trades | Win rate | Avg / trade | Total | Max drawdown |
|---|---|---|---|---|---|---|
| A baseline (live rule) | any breakout above the OR high | 239 | 39% | -0.13% | -24.6% | -30.8% |
| B min breakout 0.2% | skip tiny breakouts | 229 | 45% | -0.02% | -6.3% | -21.3% |
| C max breakout 1% | skip late/chased breakouts | 239 | 39% | -0.13% | -25.5% | -33.1% |
| D min 0.2% + max 1% | B and C together | 229 | 45% | -0.06% | -12.1% | -27.3% |
| E regime only | trade only if SPY closed above its 20-day average yesterday | 128 | 36% | -0.08% | -9.5% | -12.4% |
| F D + regime | B, C and the regime filter | 120 | 48% | +0.11% | +11.6% | -6.4% |

## Robustness: first half (to 2026-06-24) vs second half

A rule that only works in one half was probably luck.

| Variant | 1st half total | 1st half win | 2nd half total | 2nd half win |
|---|---|---|---|---|
| A baseline (live rule) | +0.8% (121) | 41% | -25.1% (118) | 36% |
| B min breakout 0.2% | +10.4% (112) | 47% | -15.1% (117) | 44% |
| C max breakout 1% | +3.1% (121) | 42% | -27.7% (118) | 36% |
| D min 0.2% + max 1% | +12.0% (112) | 48% | -21.6% (117) | 42% |
| E regime only | +1.6% (75) | 37% | -11.0% (53) | 34% |
| F D + regime | +16.3% (67) | 51% | -4.1% (53) | 45% |

## Exit reasons (baseline)

- close: 94
- stop: 109
- stop (gap): 4
- target: 32

## Last 15 baseline trades

| Day | Stock | Breakout | Exit | Return |
|---|---|---|---|---|
| 2026-11-25 | GOOGL | +0.13% | stop | -0.71% |
| 2026-11-27 | AMZN | +0.02% | target | +1.07% |
| 2026-11-30 | AMZN | +0.00% | stop | -0.49% |
| 2026-12-01 | AMD | +1.63% | close | +3.29% |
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
