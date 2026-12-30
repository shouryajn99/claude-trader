# Journal

Paper trading experiment: copy disclosed politician/fund purchases vs holding SPY.

## Start
- Start date: 2026-12-04
- Starting paper balance: $200.00 (new Alpaca paper account, confirmed via Place trade status run)
- Mode: manual (weekly research in chat, trades via Place trade workflow)
- SPY price at start: $739.22 (last trade 2026-12-03 21:09 UTC, after-hours print; Alpaca/IEX)

- Benchmark: $200 in SPY at $739.22 = 0.2706 shares

## 2026-12-04 13:22 (JST)
- Account: equity $200.00, cash $200.00 (before fill)
- Stops triggered: none (no positions)
- New disclosures found:
  - NVDA — Sen. Rand Paul bought 3x ($1K–15K each) on Nov 5/7/9, filed ~Nov 25 (Benzinga, EarningsWhispers); Rep. Salazar also bought Oct 23
  - LRCX — Rep. David Taylor bought $1K–15K Nov 24, disclosed Nov 29 (DefenseWorld/MarketBeat)
- Actions: BUY NVDA $40 (market, day order) — status "accepted", fills at US open Fri 4 Dec 09:30 ET (23:30 JST)
- Reasoning: NVDA has repeated senator buying plus a second member earlier; LRCX skipped because Taylor repeatedly flips LRCX in and out (sold Jan/Apr/Jun, bought Mar/Oct/Nov) — noise, not signal
- SPY since start: 0.0% | Portfolio since start: 0.0%

## 2026-12-09 14:23 (JST)
- Account: equity $196.61, cash $160.00
- Stops triggered: none yet — NVDA closed Dec 8 at $129.86 (-7.3%); after-hours $128.27 (-8.4%), likely stopped tonight if it opens below $128.89
- New disclosures found:
  - PEP — Rep. Harriet Hageman (spouse) bought $15K–50K + $1K–15K on Nov 9, filed Dec 3 (Unusual Whales, The Company Chronicle); C. Franklin also a recent PEP buyer
  - SPGI — Rep. Carol Devine Miller bought $15K–50K on Nov 2, filed Dec 8 (Unusual Whales)
  - LLY — Hageman spouse small buy; skipped, members net sellers (2 buys / 4 sells)
- Actions: BUY PEP $39, BUY SPGI $39 (market, day; accepted, fill at US open Dec 9)
- Reasoning: PEP = largest purchase of the week plus a second buyer; SPGI = freshest large-cap filing, meaningful size, single buyer (weaker)
- SPY since start: -1.98% ($724.57) | Portfolio since start: -1.70%
- Day-trade account (log: memory/daytrade-log.md): 2 trades (AMD -0.59%, AMZN -1.21%), ≈ -1.6%

## 2026-12-11 15:48 (JST)
- Account: equity $194.27, cash $118.32 (PEP $38.25 -1.9%, SPGI $37.70 -3.3%)
- Stops triggered: NVDA sold by check-stops on Dec 10 at $127.20 (entry $140.10, -9.2%; stop checked twice daily so it slipped past -8%)
- New disclosures found:
  - MRVL — Rep. Maria Elvira Salazar bought $1K–15K Nov 11 (filed Dec 8) and Rep. Harriet Hageman bought $1K–15K Nov 17 (filed Dec 3) — two buyers (InsiderFinance, CongressStock)
  - AVGO — Rep. John McGuire (spouse) bought $1K–15K Nov 12 (filed Dec 8); Rep. David Taylor also bought AVGO Nov 5 — two buyers in a month (InsiderFinance, DefenseWorld)
  - Also seen, not taken: MU (McGuire spouse, single buyer), META (Salazar, Nov 30, single buyer), AMZN (Salazar, Nov 5, >30 days old), PEP more buying by Wied (already held)
- Actions: BUY MRVL $38, BUY AVGO $38 (market, day; fill at US open Dec 11). Decided autonomously.
- Reasoning: both have two separate members buying, the strongest signal available this week; slots now 4/5, cash ~$42 left
- Market note: SPY fell sharply this week (-3.5% since Dec 4 close); copying old (4-6 week) buys into a falling market is the main risk
- SPY since start: -4.98% ($702.44) | Portfolio since start: -2.87%
- Day-trade account: 3 trades (AMD -0.59%, AMZN -1.21%, AMD -0.52%), no trade Dec 10; ≈ -2.1%

## 2026-12-15 15:50 (JST)
- Account: equity $198.35, cash $42.31 — AVGO +6.7%, MRVL +3.8%, PEP +1.7%, SPGI -6.5% (closest to its -8% stop)
- Stops triggered: none since last run
- New disclosures found (Dec 5–14): mostly Rep. Salazar's batch (already copied MRVL), JPM by Rep. David Taylor (traded Dec 9, filed Dec 10), executive-branch ORLY buy; no ticker with more than one new buyer
- Actions: none. Decided autonomously.
- Reasoning: only ~$42 cash = room for one final position (5/5 slots); no multi-buyer signal this week, and Taylor flips positions often (same reason LRCX was skipped). Keeping the last slot for a stronger signal.
- SPY since start: -5.32% ($699.88) | Portfolio since start: -0.83% → copy account 4.5 pts ahead of SPY
- Day-trade account: 5 trades, 1 win / 4 losses (AMD -0.59%, AMZN -1.21%, AMD -0.52%, AMD +2.44% target, AMD -3.18% stop) ≈ $194.42 (-2.8%)
- Fixes: day-bot GitHub runs were starting 40–60 min late (10:06–10:25 ET); added earlier start times and allowed up to 60 min waiting for the open. Simulated: an early start still closes the trade at the time limit.
- To do: real Alpaca stop orders for the copy account (fractional stop orders exist but only as day orders, so they'd need re-placing each morning and cancelling before manual sells) — design next run.

## 2026-12-22 14:55 (JST)
- Account: equity $205.86, cash $166.62 — PEP +0.6% (only holding before today's buy)
- Stops/targets since last run: MRVL take-profit Dec 17 at $170.08 (+17.3%); AVGO take-profit Dec 17 at $385.06 (+16.5%); SPGI stop filled at Dec 16 open $435.41 (-8.9%, stop fired after the close so it sold next morning)
- New disclosures found (Dec 12–22):
  - MSFT — Rep. Josh Gottheimer bought $50K–100K (joint) Nov 11, filed Dec 16; MSFT is the most-bought stock by Congress over the last 30 days (Kadoa) and is ~13% below his price (Unusual Whales, Trendlyne)
  - PANW — Rep. Jonathan Jackson bought $50K–100K + $15K–50K Nov 17, filed Dec 14; skipped: already +57.6% since his trade, the move has happened
  - AVGO, AMD etc. — Rep. Dan Newhouse (spouse) bought a long alphabetical list on Dec 11 (looks like a managed-account rebalance); skipped as low signal
  - WFC — Sen. McConnell $15K–50K, filed Dec 15; skipped (single buyer, listed under managed accounts)
  - Rep. Cisneros 38 buys / 34 sells — churn, skipped
- Actions: BUY MSFT $41 (market, day; fills at US open Dec 22). Decided autonomously.
- Reasoning: largest-size fresh buy, broad Congressional buying of MSFT, and we pay less than the member did
- SPY since start: -0.99% ($731.93) | Portfolio since start: +2.93% → 3.9 pts ahead of SPY
- Day-trade account: 9 live trades, 1 win / 8 losses ≈ $190.25 (-4.9%)
- Day-bot change (backtest-driven): 250-day backtest (memory/backtest.md) showed the live rule at -24.6% vs SPY +6.2%. Variant F (breakout 0.2%-1.0% + trade only when SPY is above its 20-day average) was +11.6% overall and better than the live rule in both halves (+16.3% / -4.1% vs +0.8% / -25.1%), but still lost in the second half. Switched the live bot to F as a loss-reduction, not a proven edge. Review after ~20 live trades under F.

## 2026-12-24 01:51 (JST)
- Account: equity $206.11, cash $125.62 — MSFT -0.5% (filled Dec 22 at $459.81), PEP +1.8%
- Stops triggered: none
- New disclosures found (since Dec 22 run): Sen. John Boozman filed Dec 22 — all sales (ECL, MA, ABBV, COST, AAPL, IVV); Treasury bill purchases by others. No stock purchases.
- Actions: none. Decided autonomously.
- Reasoning: no new qualifying purchase in the one day since the last run; holiday week, filings are thin
- SPY since start: -1.29% ($729.66) | Portfolio since start: +3.06% → 4.4 pts ahead of SPY
- Day-trade account: Dec 22 TSLA +0.31% (first trade under the new F filters, closed at time limit); Dec 23 no qualifying breakout. 10 live trades, 2 wins ≈ $190.78 (-4.6%)

## 2026-12-24 06:00 (JST) — code fixes, no trades
Results from here on are not strictly comparable with earlier ones:
- Stops checked about every 30 min in market hours (was twice a day, often late or after the close), so exits should land nearer -8% / +15%.
- Day bot now holds to 15:10 ET as backtested (was cut off ~14:45 on Dec 17, 18, 22), and gets out 20 min before early closes. The entry rule is unchanged.
- Day-trade cap removed: it relied on a broker field that no longer exists, and FINRA retired the rule in June 2026.
- Buys now count pending orders towards the 20% / 5-stock limits. Orders go through `trade.py` or "Place trade", never the Alpaca connector.
- Correction to the SPY comparison: SPY went ex-dividend on Dec 18 ($2.34) and opened at $734.21 on Dec 4, so the copy account's lead is about 3 points, not 4.4.

## 2026-12-25 15:48 (JST)
- Account: equity $207.59, cash $125.62 — MSFT +1.5%, PEP +3.6%
- Stops triggered: none
- New disclosures found: Rep. John James — ANT (Anthropic) purchase $1K–15K on Nov 19 IPO day (Benzinga); filing date unclear, single small buy, newly listed and very volatile — skipped. Nothing else new; Christmas Day, US markets closed.
- Actions: none. Decided autonomously.
- SPY since start: +0.12% ($740.08) | Portfolio since start: +3.80% → 3.7 pts ahead of SPY

## 2026-12-26 20:40 (JST)
- Account: equity $207.59, cash $125.62 — MSFT +1.5%, PEP +3.6% (markets closed since Dec 24)
- Stops triggered: none
- New disclosures found: Sen. Boozman (filed Dec 22, 47 days late) small buys COF, GNRC, MSI alongside many sales; Rep. McBath (filed Dec 22) small buys, mostly years-old late filings (ROK 2023, HOOD 2025), ROIV Nov 12. Skipped: single small buyers, late, mixed with selling.
- Context: over 30 days, the stock most bought by Congress is MSFT (5 members, already held); AMZN, AVGO and KLAC had 3 members each, but none of those buys were disclosed in the last 7 days
- Actions: none. Decided autonomously.
- SPY since start: +0.12% ($740.08, Dec 24 close) | Portfolio since start: +3.80%

## 2026-12-26 21:00 (JST) — process update (user asked for it; no trades)
- Picks so far, same exits for all: taken (6) averaged +2.8% over SPY, skipped (8) +1.4%. Nearly all of the taken group's lead is MRVL and AVGO, two chip stocks bought the same day. Far too few to show the picking works.
- Account: closed and open trades made about +$7.70; the same dollars in SPY over the same days would have made about +$0.23. Only ~42% of the account was invested on average, so part of the early "lead" over SPY was just holding cash while it fell.
- Correction on the day bot: on Dec 22 filter set F was adopted as "better in both halves, probably not luck". Both halves were part of the year F was chosen on. On the four earlier, unseen years F lost 11.5% (572 trades). Over five years: F -2.0%, old rule -21.3%, SPY +55.8%.
- New: disclosures.py (official House filings, fixed score), picks.csv (taken and skipped), scorecard.py (weekly), max 2 holdings per industry, "already ran 15%" limit. Hard limits and the -8%/+15% exits unchanged.

## 2026-12-26 21:20 (JST) — day bot paused, replacement rejected (no trades)
- Day bot paused at the user's request: schedules removed, and `PAUSED` in daytrade.py blocks manual starts.
- ETF trend rule tested as its replacement. Rule and pass mark were committed before the first run. Aug 2008–Dec 2026: rule +9.1%/yr with a worst drop of -25.6%; SPY +12.1%/yr with -47.2%. FAIL: the drop was small enough, but it needed to be within 1 point a year of SPY and was 3 behind.
- The 6-month version did slightly better (+10.1%/yr) but also misses the pass mark, and switching to it after seeing results is the mistake made on Dec 22.
- Second account stays in cash.

## 2026-12-30 15:40 (JST)
- Account: equity $207.19, cash $125.62 — MSFT +0.7%, PEP +3.4%
- Stops triggered: none
- New disclosures found: House index current to Dec 28. MPC (Rep. David Taylor, $1K–15K, Dec 21, filed Dec 28) scored -1: Rep. Newhouse sold it Dec 11. Senate: Sen. Boozman's Dec 22 filing (CVS, SYY, COF, GNRC, MSI, BABA, GOOGL, NVDA, all $1K–15K) scored together with House trades: best was GOOGL at 2, and the filing is over 7 days old. No other recent Senate purchases found, but the web search is not exhaustive.
- Actions: none. MSFT is the only stock at 3+, is already held, and has no new filing.
- Reasoning: nothing reached BUYABLE; holiday weeks are thin
- Tooling: scan now shows how fresh the House index is and saves its trades (house-trades.csv)
- SPY since start: -0.42% ($736.11) | Portfolio since start: +3.60% | Invested now: 39%
