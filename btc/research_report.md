# BTC Up/Down walk-forward research

Run generated 2026-12-22T05:57:16.704756+00:00. This is a paper simulation; it places no orders.

## Data and design

- Period requested: 2026-10-27T05:00:00+00:00 to 2026-12-22T05:00:00+00:00 (56 days).
- Resolved Chainlink-TWAP markets validated: 6183 (5363 15-minute; 820 hourly).
- Resolved 15-minute market starts span 2026-10-27T05:00:00+00:00 to 2026-12-22T04:45:00+00:00; hourly market starts span 2026-11-18T00:00:00+00:00 to 2026-12-22T04:00:00+00:00.
- One-minute Polymarket history markets: 837; one-minute Coinbase BTC-USD closes: 80512.
- Polymarket price history is 5-minute for the full sample and 1-minute for the latest 7 days. Historical second-level order books are unavailable.
- First 28 days are training-only. Each test-day model uses at most the preceding 28 days; the test data is never used to fit that day's forecasts.
- BTC spot is Coinbase BTC-USD, not the Chainlink TWAP settlement stream. Opening target and final price come from Gamma event metadata.
- Historical Data API prices are not archived executable asks. Net simulations add a 1.0¢ price buffer and the market's published taker fee; real fills can be worse.
- The Brownian model assumes zero drift and estimates volatility from the preceding 60 one-minute BTC returns. The Markov model propagates 5-minute states, or 1-minute states for late-entry tests, using only earlier resolved markets and requiring at least 1,000 training transitions. The time-of-week and BTC-state models use smoothed historical conditional outcome rates.

## Forecast quality and simulated entries

Brier score and log loss are proper probability scores (lower is better). Accuracy is not profitability. Edge trades are taken only where the forecast beats estimated share cost after the fee and slippage buffer; P&L is net per dollar spent. Sample counts differ: minute-resolution market baselines are limited to the latest week, while spot-only models can use the full test window; Brier deltas use only matched market/model observations.

|Horizon|Entry|Model|N|Accuracy|Brier|Log loss|Brier Δ vs market (day-bootstrap 95% CI)|Edge bets|Win rate|Net / $ spent|
|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|
|15m|1m-to-close|market|670|0.952|0.034|0.116|— —|0|—|—|
|15m|1m-to-close|brownian|2609|0.948|0.038|0.153|0.007 [-0.0019, 0.0180]|488|0.719|-0.062|
|15m|1m-to-close|markov|594|0.936|0.166|0.523|0.133 [0.1238, 0.1431]|590|0.044|-0.672|
|15m|1m-to-close|time-of-week|2609|0.512|0.252|0.698|0.216 [0.2062, 0.2263]|663|0.041|-0.693|
|15m|1m-to-close|btc-state|2609|0.949|0.048|0.198|0.017 [0.0079, 0.0246]|644|0.152|-0.624|
|15m|5m-after-open|market|2609|0.703|0.193|0.567|— —|0|—|—|
|15m|5m-after-open|brownian|2609|0.702|0.196|0.611|0.002 [-0.0001, 0.0055]|1540|0.536|-0.069|
|15m|5m-after-open|markov|2609|0.702|0.197|0.576|0.003 [0.0015, 0.0048]|1842|0.324|-0.094|
|15m|5m-after-open|time-of-week|2609|0.512|0.252|0.698|0.059 [0.0518, 0.0660]|2458|0.294|-0.108|
|15m|5m-after-open|btc-state|2609|0.701|0.207|0.604|0.013 [0.0101, 0.0172]|2302|0.404|-0.094|
|15m|5m-to-close|market|2609|0.806|0.132|0.407|— —|0|—|—|
|15m|5m-to-close|brownian|2609|0.805|0.135|0.451|0.003 [0.0006, 0.0058]|1652|0.436|-0.126|
|15m|5m-to-close|markov|2609|0.805|0.146|0.453|0.014 [0.0106, 0.0176]|2502|0.181|-0.189|
|15m|5m-to-close|time-of-week|2609|0.512|0.252|0.698|0.120 [0.1119, 0.1284]|2520|0.184|-0.188|
|15m|5m-to-close|btc-state|2609|0.804|0.155|0.489|0.023 [0.0189, 0.0279]|2434|0.306|-0.189|
|1h|1m-to-close|market|167|0.976|0.019|0.058|— —|0|—|—|
|1h|1m-to-close|brownian|652|0.969|0.021|0.095|0.007 [-0.0009, 0.0183]|149|0.872|-0.077|
|1h|1m-to-close|markov|125|0.960|0.227|0.647|0.207 [0.1999, 0.2182]|125|0.032|-0.908|
|1h|1m-to-close|time-of-week|652|0.503|0.252|0.697|0.232 [0.2238, 0.2416]|166|0.024|-0.934|
|1h|1m-to-close|btc-state|652|0.971|0.036|0.176|0.025 [0.0121, 0.0420]|167|0.048|-0.933|
|1h|5m-after-open|market|652|0.607|0.228|0.647|— —|0|—|—|
|1h|5m-after-open|brownian|652|0.609|0.229|0.677|0.001 [-0.0018, 0.0035]|393|0.504|-0.003|
|1h|5m-after-open|markov|652|0.578|0.232|0.655|0.004 [-0.0004, 0.0077]|559|0.426|-0.037|
|1h|5m-after-open|time-of-week|652|0.503|0.252|0.697|0.024 [0.0148, 0.0322]|597|0.400|-0.059|
|1h|5m-after-open|btc-state|652|0.606|0.239|0.672|0.011 [0.0040, 0.0179]|586|0.473|-0.043|
|1h|5m-to-close|market|652|0.917|0.061|0.192|— —|0|—|—|
|1h|5m-to-close|brownian|652|0.916|0.063|0.228|0.002 [-0.0011, 0.0064]|373|0.496|-0.099|
|1h|5m-to-close|markov|652|0.906|0.173|0.536|0.112 [0.1025, 0.1215]|651|0.081|-0.572|
|1h|5m-to-close|time-of-week|652|0.503|0.252|0.697|0.191 [0.1772, 0.2042]|649|0.092|-0.551|
|1h|5m-to-close|btc-state|652|0.917|0.083|0.313|0.022 [0.0139, 0.0305]|640|0.148|-0.586|
|1h|midpoint|market|652|0.735|0.167|0.497|— —|0|—|—|
|1h|midpoint|brownian|652|0.742|0.172|0.570|0.004 [0.0001, 0.0105]|459|0.440|-0.129|
|1h|midpoint|markov|652|0.753|0.177|0.530|0.010 [0.0017, 0.0161]|628|0.255|-0.163|
|1h|midpoint|time-of-week|652|0.503|0.252|0.697|0.085 [0.0680, 0.1003]|630|0.271|-0.139|
|1h|midpoint|btc-state|652|0.744|0.196|0.581|0.029 [0.0230, 0.0350]|616|0.321|-0.208|

### Transaction-cost sensitivity

Net-per-dollar and quarter-Kelly returns under fee-only, +1¢, and +3¢ entry-price buffers. The history contains no archived asks, so even fee-only is an optimistic bound.

|Horizon|Entry|Model|Net / $ at 0¢|at 1¢|at 3¢|Quarter Kelly return at 0¢|at 1¢|at 3¢|
|---|---|---|---:|---:|---:|---:|---:|---:|
|15m|1m-to-close|market|0.048|—|—|0.36%|0.00%|0.00%|
|15m|1m-to-close|brownian|0.274|-0.062|-0.106|-20.07%|-27.29%|-29.02%|
|15m|1m-to-close|markov|-0.346|-0.672|-0.782|-96.40%|-98.49%|-99.06%|
|15m|1m-to-close|time-of-week|-0.395|-0.693|-0.792|-98.07%|-99.20%|-99.51%|
|15m|1m-to-close|btc-state|-0.331|-0.624|-0.743|-96.24%|-97.78%|-92.40%|
|15m|5m-after-open|market|0.071|—|—|0.20%|0.00%|0.00%|
|15m|5m-after-open|brownian|-0.056|-0.069|-0.091|-52.67%|-44.61%|-37.14%|
|15m|5m-after-open|markov|-0.072|-0.094|-0.135|-67.89%|-71.82%|-81.26%|
|15m|5m-after-open|time-of-week|-0.071|-0.108|-0.172|-87.44%|-94.27%|-98.42%|
|15m|5m-after-open|btc-state|-0.068|-0.094|-0.144|-81.12%|-87.87%|-95.16%|
|15m|5m-to-close|market|-0.126|—|—|-0.93%|0.00%|0.00%|
|15m|5m-to-close|brownian|-0.071|-0.126|-0.161|-72.97%|-71.48%|-60.72%|
|15m|5m-to-close|markov|-0.090|-0.189|-0.305|-97.20%|-99.53%|-99.91%|
|15m|5m-to-close|time-of-week|-0.084|-0.188|-0.306|-97.00%|-99.61%|-99.97%|
|15m|5m-to-close|btc-state|-0.089|-0.189|-0.310|-97.15%|-99.57%|-99.93%|
|1h|1m-to-close|market|0.861|—|—|0.01%|0.00%|0.00%|
|1h|1m-to-close|brownian|-0.077|-0.077|-0.052|-8.15%|-6.79%|-4.65%|
|1h|1m-to-close|markov|-0.906|-0.908|-0.913|-67.85%|-67.80%|-68.11%|
|1h|1m-to-close|time-of-week|-0.932|-0.934|-0.937|-78.81%|-78.78%|-78.90%|
|1h|1m-to-close|btc-state|-0.932|-0.933|-0.934|-78.77%|-78.38%|-75.16%|
|1h|5m-after-open|market|-0.500|—|—|-0.02%|0.00%|0.00%|
|1h|5m-after-open|brownian|0.025|-0.003|-0.034|8.97%|5.19%|-3.62%|
|1h|5m-after-open|markov|-0.028|-0.037|-0.093|-16.15%|-24.53%|-23.16%|
|1h|5m-after-open|time-of-week|-0.041|-0.059|-0.117|-22.98%|-34.13%|-44.64%|
|1h|5m-after-open|btc-state|-0.021|-0.043|-0.094|-15.39%|-26.58%|-36.13%|
|1h|5m-to-close|market|—|—|—|0.00%|0.00%|0.00%|
|1h|5m-to-close|brownian|-0.085|-0.099|-0.129|-10.02%|-14.96%|-13.35%|
|1h|5m-to-close|markov|-0.510|-0.572|-0.643|-97.07%|-97.82%|-98.47%|
|1h|5m-to-close|time-of-week|-0.488|-0.551|-0.631|-96.66%|-97.59%|-98.41%|
|1h|5m-to-close|btc-state|-0.519|-0.586|-0.661|-97.28%|-97.93%|-98.42%|
|1h|midpoint|market|0.216|—|—|0.06%|0.00%|0.00%|
|1h|midpoint|brownian|-0.045|-0.129|-0.171|-34.97%|-36.50%|-27.44%|
|1h|midpoint|markov|-0.114|-0.163|-0.248|-58.39%|-65.95%|-73.17%|
|1h|midpoint|time-of-week|-0.095|-0.139|-0.205|-52.38%|-62.03%|-73.71%|
|1h|midpoint|btc-state|-0.144|-0.208|-0.288|-68.41%|-74.03%|-79.79%|

## Kelly and Martingale sizing

Kelly is a stake-sizing rule, not a way to price a contract or create predictive edge. The table compounds only out-of-sample model forecasts in a separate $1,000 hypothetical account for each horizon/entry/model. Full Kelly is uncapped; quarter Kelly is capped at 1% of current bankroll. These results still depend on unverified historical fills and probability calibration.

|Horizon|Entry|Model|Full Kelly return|Full max drawdown|Quarter Kelly bets|Quarter return|Quarter max drawdown|
|---|---|---|---:|---:|---:|---:|---:|
|15m|1m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|15m|1m-to-close|brownian|-100.00%|100.00%|488|-27.29%|40.44%|
|15m|1m-to-close|markov|-100.00%|100.00%|590|-98.49%|98.49%|
|15m|1m-to-close|time-of-week|-100.00%|100.00%|663|-99.20%|99.20%|
|15m|1m-to-close|btc-state|-100.00%|100.00%|644|-97.78%|97.78%|
|15m|5m-after-open|market|0.00%|0.00%|0|0.00%|0.00%|
|15m|5m-after-open|brownian|-100.00%|100.00%|1540|-44.61%|47.48%|
|15m|5m-after-open|markov|-100.00%|100.00%|1842|-71.82%|81.93%|
|15m|5m-after-open|time-of-week|-100.00%|100.00%|2458|-94.27%|96.17%|
|15m|5m-after-open|btc-state|-100.00%|100.00%|2302|-87.87%|91.45%|
|15m|5m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|15m|5m-to-close|brownian|-100.00%|100.00%|1652|-71.48%|74.40%|
|15m|5m-to-close|markov|-100.00%|100.00%|2502|-99.53%|99.59%|
|15m|5m-to-close|time-of-week|-100.00%|100.00%|2520|-99.61%|99.68%|
|15m|5m-to-close|btc-state|-100.00%|100.00%|2434|-99.57%|99.70%|
|1h|1m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|1m-to-close|brownian|-100.00%|100.00%|149|-6.79%|7.30%|
|1h|1m-to-close|markov|-100.00%|100.00%|125|-67.80%|67.80%|
|1h|1m-to-close|time-of-week|-100.00%|100.00%|166|-78.78%|78.78%|
|1h|1m-to-close|btc-state|-100.00%|100.00%|167|-78.38%|78.38%|
|1h|5m-after-open|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|5m-after-open|brownian|-100.00%|100.00%|393|5.19%|15.23%|
|1h|5m-after-open|markov|-99.54%|99.74%|559|-24.53%|35.84%|
|1h|5m-after-open|time-of-week|-100.00%|100.00%|597|-34.13%|43.62%|
|1h|5m-after-open|btc-state|-100.00%|100.00%|586|-26.58%|36.73%|
|1h|5m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|5m-to-close|brownian|-100.00%|100.00%|373|-14.96%|20.42%|
|1h|5m-to-close|markov|-100.00%|100.00%|651|-97.82%|98.02%|
|1h|5m-to-close|time-of-week|-100.00%|100.00%|649|-97.59%|97.84%|
|1h|5m-to-close|btc-state|-100.00%|100.00%|640|-97.93%|98.13%|
|1h|midpoint|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|midpoint|brownian|-100.00%|100.00%|459|-36.50%|42.89%|
|1h|midpoint|markov|-100.00%|100.00%|628|-65.95%|65.95%|
|1h|midpoint|time-of-week|-100.00%|100.00%|630|-62.03%|62.03%|
|1h|midpoint|btc-state|-100.00%|100.00%|616|-74.03%|74.03%|

### Favorite-bet Martingale comparison

Each market's favorite is bet at the sampled quote. The capped Martingale doubles the cash stake after a loss up to $32, resetting after a win; it does not change the chosen side or improve the forecast.

|Horizon|Entry|Bets|Flat $1 net|Martingale net|Max stake|Max loss streak|Max drawdown|
|---|---|---:|---:|---:|---:|---:|---:|
|15m|1m-to-close|670|$0.47|$-1.52|$4.00|2|$7.29|
|15m|5m-after-open|2609|$-49.01|$-98.95|$32.00|6|$151.19|
|15m|5m-to-close|2609|$-80.98|$-66.36|$8.00|3|$79.85|
|1h|1m-to-close|167|$2.11|$2.11|$2.00|1|$2.15|
|1h|5m-after-open|652|$-10.80|$11.04|$32.00|7|$99.36|
|1h|5m-to-close|652|$-0.73|$-0.52|$4.00|2|$7.24|
|1h|midpoint|652|$-22.44|$-21.62|$16.00|4|$47.55|

## Coverage and exclusions

- Candidate windows: 6720; validated resolved markets: 6183.
- Metadata request errors: 0; price-history errors: 0; Binance candle request errors: 81; Coinbase candle request errors: 0. Coinbase fallback supplied the BTC series.
- Any window without resolved binary outcomes, matching Chainlink TWAP rule/source, published target/final values, or usable historical quotes is excluded and counted in the accompanying JSON.

## Interpretation

Use this pilot to check whether models add calibrated information to the market price, not to select a live betting rule. The 56-day sample contains about 8.0 weekly cycles, markets overlap in time, exchange spot is a proxy for Chainlink, and Data API history is not an order-book replay. Day-cluster bootstrap intervals are descriptive, not a guarantee of future performance. Do not infer a repeatable time-of-week edge or deploy Kelly from this sample alone.

Martingale changes stake size, not the conditional expected value of a bet. Its capped doubling comparison is shown against flat $1 bets on the market favorite; it can create larger drawdowns and is not a signal.

## Reproduce

From this directory, run `py research_backtest.py --days 56 --fast-days 7 --end-utc "2026-12-22T05:00:00+00:00"` to recreate this window. Public responses are cached under `.cache/crypto-research/` and are excluded from Git. The script uses no credentials and never submits orders.

Sources: [Gamma market API](https://docs.polymarket.com/api-reference/markets/list-markets), [Polymarket token price history](https://docs.polymarket.com/api-reference/markets/get-a-tokens-price-history), [Binance public klines](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints), [Coinbase public candles](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles).
