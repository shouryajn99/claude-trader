# claude-trader

A paper-trading experiment where Claude copies publicly disclosed stock
purchases by US politicians and large funds, using Alpaca's paper account.

- `CLAUDE.md` — strategy and rules Claude follows on every run
- `memory/journal.md` — Claude's log of trades and reasoning
- `trade.py` — Alpaca helper with the risk limits enforced in code

- `tests/` — offline tests with a fake broker: `python -m unittest discover tests`

## Setup
1. `pip install -r requirements.txt`
2. Set environment variables (never commit them):
   - `ALPACA_API_KEY`
   - `ALPACA_SECRET_KEY`
   - `ALPACA_PAPER=true`
3. Test: `python trade.py account`

## Two experiments (separate $200 paper accounts)

**Update 2026-12-26:** the day bot is paused (no edge over five years) and its ETF trend replacement failed its backtest, so the second account is idle.

| | Copy trading | Day trading (paused) |
|---|---|---|
| Strategy | Copy disclosed Congress/fund buys, hold weeks | Opening-range breakout, flat by 15:10 ET (20 min before an early close) |
| Runs | Tue/Fri, started by the user after a Discord reminder; stops checked about every 30 min | Once a day, checks every minute (`daytrade.yml`), backup close (`daytrade-safety.yml`) |
| Code | `trade.py` | `daytrade.py` |
| Secrets | `ALPACA_API_KEY`, `ALPACA_SECRET_KEY` | `DT_ALPACA_KEY`, `DT_ALPACA_SECRET` |
| Log | `memory/journal.md` | `memory/daytrade-log.md` |
| Alpaca account | "Claude Trading" PA3ESQ328 | "Day Trading" PA3HY67BK |

Both need `ALPACA_PAPER=true`. Benchmark for both: SPY from 2026-12-04 ($739.22).

Paper trading only. Not financial advice.
