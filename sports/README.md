# Late-game favorites

Run `python backtest.py` from this directory. Python standard library only. The script caches the public responses locally. The included results.json contains every game, exclusions, reconstructed entries and six scenario totals.

The pilot uses completed ESPN games dated December 16–21, 2026. The decision is the first timestamped play in the 30 seconds starting at 3:00 remaining in NBA Q4 or 2:00 remaining in NHL period 3. The NHL feed reports elapsed period time. Overtime still counts for settlement. Scheduled game time and hindsight knowledge of the final whistle do not determine entry.

Match the ESPN game to a Polymarket moneyline by date and team slug. Select each side's most recent 60-second price bucket completed by the play timestamp, with bucket start at most 120 seconds old. Exclude inconsistent, terminal or missing prices. Thresholds include equality and overlap. Final payout comes from Polymarket.

Each league and threshold starts a separate $1,000 simulated cash account. Using only games settled before December 19 00:00 UTC, estimate the mean excess win rate above the entry quote, shrinking toward zero with 20 zero-excess observations. Add that adjustment to each later quote to estimate win probability. Approximate cost per share with the quote plus one cent (capped at $1) and the market's published taker fee. Full Kelly fraction is (probability minus cost) / (1 minus cost). Use one quarter of positive Kelly, capped at 1% of available cash, and reserve cash until settlement. The one-share comparison buys every qualifying favorite, including ones Kelly skips.

Historical quotes and archived play timestamps cannot establish a real fill. Spreads, depth, suspensions, and original feed arrival times are unverified. Late goals and timeouts can make even a one-minute price snapshot stale. Coverage exclusions can bias the sample. Only 2–7 qualifying training games per scenario were available. These figures are exploratory.

|League|Threshold|Test wins / qualifying games|One-share total P&L|Kelly bets|Kelly total P&L|
|---|---:|---:|---:|---:|---:|
|NBA|75%|23/25|-$0.58|14|+$3.69|
|NBA|80%|21/21|+$0.60|0|$0|
|NBA|85%|20/20|+$0.44|0|$0|
|NHL|75%|15/15|+$0.75|6|+$0.69|
|NHL|80%|15/15|+$0.75|6|+$0.69|
|NHL|85%|14/14|+$0.60|6|+$0.69|

92 completed games screened, 58 usable, 20 missing recent prices, 9 unmatched slugs, and 5 missing clock triggers. This pilot does not establish a profitable threshold.
