# claude-trader

A paper-trading experiment where Claude copies publicly disclosed stock
purchases by US politicians and large funds, using Alpaca's paper account.

- `CLAUDE.md` — strategy and rules Claude follows on every run
- `memory/journal.md` — Claude's log of trades and reasoning
- `trade.py` — Alpaca helper with the risk limits enforced in code

## Setup
1. `pip install -r requirements.txt`
2. Set environment variables (never commit them):
   - `ALPACA_API_KEY`
   - `ALPACA_SECRET_KEY`
   - `ALPACA_PAPER=true`
3. Test: `python trade.py account`

Paper trading only. Not financial advice.
