# BTC late-entry rule paper study

Frozen cutoff: 2026-12-22T15:15:00+00:00. Historical simulation only; no orders.

## Strategy definitions and evaluation

- **1h / 5m to close:** at minute 55, choose Up if Coinbase BTC-USD is above the published market target; otherwise Down.
- **15m / 2m to close:** at minute 13, apply the same spot-versus-target rule.
- Models are evaluated on a rolling-origin holdout covering 7 days. Each daily fit sees only same-horizon markets settled in the preceding 28 days; model settings are fixed rather than selected against the holdout.
- The supervised comparisons are L2 logistic regression and a depth-2 decision tree. Baselines include spot-side, Brownian-direction, Brownian-value selection, lagged-outcome Markov, and market-implied probability.
- Day-cluster bootstrap intervals are reported only with at least 10 distinct test dates; this short test window does not meet that threshold.

Accuracy is the share of directional forecasts that match final market settlement. Direction-following rows buy only the forecast side when its probability exceeds estimated all-in cost. `brownian-value` instead selects the side with the largest expected-value margin and can bet against the Brownian majority direction. P&L is normalized per $1 of entry cost.

## 1-hour market, enter 5 minutes before close

- OOS dates: 2026-12-15, 2026-12-16, 2026-12-17, 2026-12-18, 2026-12-19, 2026-12-20, 2026-12-21, 2026-12-22; forecast rows: 166; both outcome quotes available: 166; mean quote age: 0.000s.
- Minimum daily training sample: 647 markets. Spot-side hit rate: 0.910; market-implied direction hit rate on paired-quote rows: 0.916.
- Prior-market outcomes: lag-1 hit rate 0.452 across 166 markets; next-Up rate was 56.79% after prior Down (n=81) and 47.06% after prior Up (n=85).

|Model|Forecast accuracy|Brier|Trades (1¢)|Win rate|Mean net / $1 (1¢)|Total net¹|Trades (3¢)|Mean net / $1 (3¢)|Total net¹|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|spot-side|0.910|0.090|166|0.910|-0.023|-3.828|166|-0.033|-5.450|
|brownian|0.910|0.065|32|0.906|-0.055|-1.775|27|-0.081|-2.190|
|brownian-value|0.910|0.065|94|0.415|-0.269|-25.252|67|-0.181|-12.158|
|lag-markov|0.482|0.254|92|0.109|-0.557|-51.213|92|-0.596|-54.800|
|logistic|0.910|0.064|32|0.656|-0.090|-2.866|23|-0.019|-0.447|
|shallow-tree|0.910|0.070|42|0.762|-0.101|-4.237|30|-0.178|-5.330|
|market|0.916|0.062|0|—|—|0.000|0|—|0.000|

¹ Total assumes a flat $1 stake on every qualifying trade; no compounding.

## 15-minute market, enter 2 minutes before close

- OOS dates: 2026-12-15, 2026-12-16, 2026-12-17, 2026-12-18, 2026-12-19, 2026-12-20, 2026-12-21, 2026-12-22; forecast rows: 660; both outcome quotes available: 660; mean quote age: 6.727s.
- Minimum daily training sample: 2676 markets. Spot-side hit rate: 0.889; market-implied direction hit rate on paired-quote rows: 0.891.
- Prior-market outcomes: lag-1 hit rate 0.492 across 660 markets; next-Up rate was 49.41% after prior Down (n=340) and 47.81% after prior Up (n=320).

|Model|Forecast accuracy|Brier|Trades (1¢)|Win rate|Mean net / $1 (1¢)|Total net¹|Trades (3¢)|Mean net / $1 (3¢)|Total net¹|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|spot-side|0.889|0.111|660|0.889|-0.017|-10.981|660|-0.029|-18.920|
|brownian|0.889|0.079|150|0.907|0.030|4.525|113|0.024|2.682|
|brownian-value|0.889|0.079|393|0.445|-0.063|-24.929|270|-0.061|-16.543|
|lag-markov|0.514|0.250|312|0.103|-0.535|-167.049|307|-0.593|-182.167|
|logistic|0.888|0.082|175|0.709|-0.036|-6.284|140|-0.024|-3.347|
|shallow-tree|0.886|0.086|188|0.739|-0.033|-6.245|153|-0.032|-4.857|
|market|0.891|0.079|0|—|—|0.000|0|—|0.000|

¹ Total assumes a flat $1 stake on every qualifying trade; no compounding.

## Interpretation

Best observed in this local replay was 15m_last2m / brownian: 3.02% net per $1 staked over 150 trades at 1¢ slippage. It remained positive at 3¢ (2.37% over 113 trades).

That short-horizon result is not proof of an edge: it covers only eight partial UTC dates, so no day-cluster confidence interval is reported. The previous full 90-day exploration's post-hoc-selected 1h Brownian value-selection cell showed +7.99% per $1 at 1¢ (468 trades), but its day-bootstrap 95% interval was [-16.98%, +39.19%] and its 3¢ stress was -7.17% (326 trades). The current 1h Brownian value-selection row returned -26.86% at 1¢ over 94 trades; the direct spot-side rule returned -2.31%. This evidence does not justify calling the strategy production-ready.

## Named paper-trading platforms

|Platform|What public documentation says|Why no platform-specific result is reported|
|---|---|---|
|PredictMirror|Browser/local-storage simulator; live book and slippage; no sign-up.|Live-only, no historical replay/API to run the past entry timestamps.|
|PolyTrackers|Mock trading requires a user-issued Agent API key with `mock:trade`; a documented sports-gap REST route is strategy-specific.|No key supplied; no authenticated trade or account access. Cannot claim an executed BTC experiment.|
|PolySimulator|Paper orders simulate against live odds; API trade key required; supports BTC Up/Down 1H and 15M when active.|No key supplied and historical endpoint is not a replay of archived order books.|
|Polysandbox|Paper FAK/GTC orders use live CLOB bid/ask; API key required.|No key supplied; live fills cannot reproduce historical entries.|
|PaperMarket|Public repository says backend is currently down; market sync is every 10 minutes.|Unavailable per its README and too slow to validate 2m/5m cutoffs.|

The table is a capability check, not a platform benchmark. A fair cross-platform comparison would need identical timestamps, market IDs, account state, fees, and comparable order-book fills. This historical archive lacks executable historical books, and no credentials were provided or accessed.

## Limitations

- Historical Polymarket last prices are not archived asks or depth; 1c and 3c buffers are cost stresses, not verified fills.
- Coinbase spot is a proxy for the official Chainlink TWAP target and settlement stream.
- The 1h market family only has about five weeks of resolved coverage; 28-day training leaves a short holdout.
- One-minute outcome-price history is limited to the recent week, so the 15m two-minute-entry evaluation is short.
- Seven evaluation days are too few for reliable confidence intervals, platform rankings, or production-readiness claims.
- Neural networks and language models are not used: this data is small, tabular, and time-dependent; greater model complexity would increase overfit risk rather than establish an edge.
- No external platform account, API key, browser storage, or real-money order was accessed.

## Reproducibility

From `btc/`, run `py entry_rule_study.py --as-of 2026-12-22T15:15:00Z --days 90 --fast-days 7` and `py -m unittest -v test_entry_rule_study.py`. Public market/candle responses use the existing ignored research cache.

Sources: [PolySimulator developer docs](https://docs.polysimulator.com/quickstart), [PolySimulator Up/Down markets](https://docs.polysimulator.com/market-data/updown-markets), [Polysandbox docs](https://docs.polysandbox.trade/getting-started/overview.md), [PolyTrackers API docs](https://polytrackers.com/docs/api), [PredictMirror](https://predictmirror.com/), [PaperMarket repository](https://github.com/natedemoss/papermarket).
