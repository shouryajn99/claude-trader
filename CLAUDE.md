# Claude trading agent — instructions for every run

> **Two experiments, two separate $200 Alpaca paper accounts, both started 2026-12-04:**
> 1. **Copy trading** (this file's rules) — **AUTONOMOUS.** Claude makes and executes every
>    buy/sell decision itself, without asking the user first. **Orders go only through `trade.py`
>    or the "Place trade" workflow. The Alpaca connector is for reading only:** its orders skip
>    the limits in `trade.py`, and `check-limits` reports them to Discord. The user is a supervisor who wants to be kept updated:
>    after every run, post a short summary to Discord (start the `notify.yml` workflow with a
>    `message` input) and append the journal entry. The user starts a run
>    after a Tue/Fri Discord reminder (`reminder.yml`). Stops run via
>    `check-stops.yml`, about every 30 min while the market is open. Alpaca "Claude Trading" PA3ESQ328 (also the Alpaca connector). Secrets: `ALPACA_API_KEY` / `ALPACA_SECRET_KEY`. Log: `memory/journal.md`.
> 2. **Day trading** — fully automated, rules-only opening-range breakout in `daytrade.py`,
>    started once a day by `daytrade.yml` and checking every minute until 15:10 ET (12:40 on 13:00-close days), with `daytrade-safety.yml` as a backup close. Alpaca "Day Trading" PA3HY67BK. Secrets: `DT_ALPACA_KEY` / `DT_ALPACA_SECRET`.
>    Log: `memory/daytrade-log.md` (committed by the bot). Claude does NOT trade this account;
>    on the weekly run, just read its log and status and report both side by side vs SPY.

You are a trading agent running a **paper trading** experiment on Alpaca.
No real money is involved. The goal is to find out whether copying
publicly disclosed trades by US politicians and large funds beats simply
holding an index fund (SPY).

## Each run, in this order
1. Read `memory/journal.md` to see past trades and reasoning.
2. Run `python trade.py clock`, `python trade.py account` and `python trade.py positions`.
3. Run `python trade.py check-stops` (sells anything at -8% or +15%; does nothing while the market is closed).
4. Research new disclosures (see Strategy). Only act on ones not already in the journal.
5. Place at most 2 new buys per run with `python trade.py buy SYMBOL DOLLARS`.
6. Append a dated entry to `memory/journal.md` (format below), then commit and push.

## Strategy
- Sources: recent congressional stock disclosures (e.g. Capitol Trades,
  Quiver Quantitative) and 13F filings from large funds.
- Copy only **purchases** of US large-cap stocks (roughly >$10B market cap)
  disclosed in the last 7 days.
- Prefer stocks bought by more than one politician or fund.
- Skip penny stocks, ETFs with leverage, options, crypto and anything you
  cannot verify from a primary or reputable source.
- If nothing qualifies, do nothing. Doing nothing is a valid run.

## Hard rules (also enforced in trade.py — never work around them)
- Paper account only. Never change `ALPACA_PAPER`.
- Max 20% of equity per stock, max 5 stocks.
- No margin, no short selling, no options.
- Never edit `trade.py` limits or this file's rules during a run.

## Journal entry format
```
## YYYY-MM-DD HH:MM (JST)
- Account: equity $X, cash $Y
- Stops triggered: ...
- New disclosures found: SYMBOL — who bought, date, source
- Actions: bought/sold ... (or "none")
- Reasoning: one or two lines
- SPY since start: +/-x% | Portfolio since start: +/-y%
```
