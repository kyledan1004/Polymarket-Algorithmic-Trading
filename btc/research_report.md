# BTC Up/Down walk-forward research

Run generated 2026-12-22T06:30:39.601128+00:00. This is a paper simulation; it places no orders.

## Data and design

- Period requested: 2026-09-23T06:00:00+00:00 to 2026-12-22T06:00:00+00:00 (90 days).
- Resolved Chainlink-TWAP markets validated: 9446 (8625 15-minute; 821 hourly).
- Resolved 15-minute market starts span 2026-09-23T06:00:00+00:00 to 2026-12-22T05:45:00+00:00; hourly market starts span 2026-11-18T00:00:00+00:00 to 2026-12-22T05:00:00+00:00.
- Polymarket 5-minute history: 7072 markets with paired Up/Down histories (2026-10-18T00:00:00+00:00 to 2026-12-22T05:45:00+00:00); 1-minute history: 837 markets with paired Up/Down histories (2026-12-15T06:00:00+00:00 to 2026-12-22T05:45:00+00:00).
- One-minute Coinbase BTC-USD closes: 129472.
- Five-minute market history is requested across the sample; actual availability varies by market. One-minute market history is requested for the latest 7 days. Historical second-level order books are unavailable.
- First 28 days are training-only. Each test-day model uses at most the preceding 28 days; the test data is never used to fit that day's forecasts.
- BTC spot is Coinbase BTC-USD, not the Chainlink TWAP settlement stream. Opening target and final price come from Gamma event metadata.
- Historical Data API prices are not archived executable asks. Net simulations add a 1.0¢ price buffer and the market's published taker fee; real fills can be worse.
- The Brownian model assumes zero drift and estimates volatility from the preceding 60 one-minute BTC returns. The Markov model propagates 5-minute states, or 1-minute states for late-entry tests, using only earlier resolved markets and requiring at least 1,000 training transitions. The time-of-week and BTC-state models use smoothed historical conditional outcome rates.

## Forecast quality and simulated entries

Brier score and log loss are proper probability scores (lower is better). Accuracy is not profitability. Edge trades are taken only where the forecast beats estimated share cost after the fee and slippage buffer; P&L is net per dollar spent. The net P&L interval resamples days with trades. Market and Markov models require usable fine-grained quotes, so their sample counts can be smaller than spot/outcome models, which use the full test window. Brier deltas use only matched market/model observations.

|Horizon|Entry|Model|N|Accuracy|Brier|Log loss|Brier Δ vs market (day-bootstrap 95% CI)|Edge bets|Win rate|Net / $ spent (day-bootstrap 95% CI)|
|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|
|15m|1m-to-close|market|670|0.952|0.034|0.117|— —|0|—|— —|
|15m|1m-to-close|brownian|5867|0.944|0.041|0.154|0.007 [-0.0019, 0.0180]|488|0.721|-0.060 [-0.1837, 0.1120]|
|15m|1m-to-close|markov|598|0.938|0.167|0.524|0.134 [0.1242, 0.1435]|594|0.044|-0.674 [-0.9124, -0.4377]|
|15m|1m-to-close|time-of-week|5867|0.513|0.252|0.696|0.216 [0.2063, 0.2266]|663|0.041|-0.693 [-0.9009, -0.4724]|
|15m|1m-to-close|btc-state|5867|0.945|0.052|0.210|0.017 [0.0080, 0.0246]|643|0.152|-0.623 [-0.7714, -0.4271]|
|15m|5m-after-open|market|5867|0.701|0.194|0.567|— —|0|—|— —|
|15m|5m-after-open|brownian|5867|0.701|0.195|0.589|0.002 [-0.0005, 0.0037]|4074|0.527|-0.002 [-0.0421, 0.0400]|
|15m|5m-after-open|markov|5867|0.701|0.196|0.573|0.002 [0.0009, 0.0032]|4512|0.339|-0.045 [-0.0883, 0.0025]|
|15m|5m-after-open|time-of-week|5867|0.513|0.252|0.696|0.058 [0.0532, 0.0619]|5615|0.301|-0.064 [-0.1058, -0.0187]|
|15m|5m-after-open|btc-state|5867|0.699|0.207|0.605|0.014 [0.0113, 0.0158]|5301|0.400|-0.072 [-0.1064, -0.0324]|
|15m|5m-to-close|market|5867|0.806|0.130|0.402|— —|0|—|— —|
|15m|5m-to-close|brownian|5867|0.805|0.134|0.427|0.003 [0.0007, 0.0061]|4129|0.460|-0.049 [-0.0965, 0.0105]|
|15m|5m-to-close|markov|5867|0.805|0.144|0.450|0.014 [0.0119, 0.0161]|5688|0.183|-0.176 [-0.2436, -0.1128]|
|15m|5m-to-close|time-of-week|5867|0.513|0.252|0.696|0.121 [0.1154, 0.1266]|5721|0.187|-0.174 [-0.2365, -0.1141]|
|15m|5m-to-close|btc-state|5867|0.805|0.155|0.488|0.025 [0.0217, 0.0279]|5556|0.297|-0.191 [-0.2563, -0.1257]|
|1h|1m-to-close|market|167|0.976|0.019|0.058|— —|0|—|— —|
|1h|1m-to-close|brownian|821|0.973|0.019|0.082|0.007 [-0.0009, 0.0184]|149|0.872|-0.077 [-0.1377, -0.0249]|
|1h|1m-to-close|markov|126|0.952|0.227|0.647|0.208 [0.2001, 0.2181]|126|0.032|-0.909 [-0.9662, -0.8745]|
|1h|1m-to-close|time-of-week|821|0.508|0.251|0.696|0.232 [0.2236, 0.2413]|166|0.024|-0.934 [-0.9791, -0.8907]|
|1h|1m-to-close|btc-state|821|0.942|0.051|0.219|0.025 [0.0120, 0.0422]|167|0.048|-0.933 [-0.9819, -0.8823]|
|1h|5m-after-open|market|821|0.619|0.225|0.641|— —|0|—|— —|
|1h|5m-after-open|brownian|821|0.624|0.226|0.664|0.001 [-0.0021, 0.0026]|506|0.510|0.009 [-0.0714, 0.0981]|
|1h|5m-after-open|markov|725|0.588|0.231|0.653|0.003 [-0.0008, 0.0078]|620|0.423|-0.039 [-0.1296, 0.0430]|
|1h|5m-after-open|time-of-week|821|0.508|0.251|0.696|0.026 [0.0185, 0.0345]|757|0.388|-0.086 [-0.1571, -0.0173]|
|1h|5m-after-open|btc-state|821|0.600|0.238|0.670|0.013 [0.0054, 0.0209]|738|0.472|-0.051 [-0.1392, 0.0290]|
|1h|5m-to-close|market|821|0.915|0.062|0.198|— —|0|—|— —|
|1h|5m-to-close|brownian|821|0.915|0.063|0.224|0.001 [-0.0012, 0.0050]|468|0.506|0.080 [-0.1698, 0.3919]|
|1h|5m-to-close|markov|725|0.905|0.174|0.538|0.112 [0.1019, 0.1211]|724|0.083|-0.473 [-0.6674, -0.2198]|
|1h|5m-to-close|time-of-week|821|0.508|0.251|0.696|0.189 [0.1775, 0.2013]|816|0.091|-0.484 [-0.6746, -0.2871]|
|1h|5m-to-close|btc-state|821|0.889|0.098|0.349|0.036 [0.0231, 0.0529]|807|0.141|-0.505 [-0.7016, -0.3110]|
|1h|midpoint|market|821|0.733|0.169|0.500|— —|0|—|— —|
|1h|midpoint|brownian|821|0.739|0.173|0.559|0.004 [-0.0002, 0.0088]|585|0.450|-0.088 [-0.2162, 0.0407]|
|1h|midpoint|markov|725|0.750|0.178|0.532|0.008 [0.0016, 0.0142]|696|0.256|-0.144 [-0.2634, -0.0145]|
|1h|midpoint|time-of-week|821|0.508|0.251|0.696|0.082 [0.0687, 0.0985]|794|0.272|-0.117 [-0.2382, -0.0059]|
|1h|midpoint|btc-state|821|0.717|0.201|0.592|0.033 [0.0247, 0.0417]|776|0.318|-0.172 [-0.2578, -0.0752]|

### Transaction-cost sensitivity

Net-per-dollar and quarter-Kelly returns under fee-only, +1¢, and +3¢ entry-price buffers. The history contains no archived asks, so even fee-only is an optimistic bound.

|Horizon|Entry|Model|Net / $ at 0¢|at 1¢|at 3¢|Quarter Kelly return at 0¢|at 1¢|at 3¢|
|---|---|---|---:|---:|---:|---:|---:|---:|
|15m|1m-to-close|market|0.048|—|—|0.36%|0.00%|0.00%|
|15m|1m-to-close|brownian|0.277|-0.060|-0.103|-19.10%|-26.56%|-28.34%|
|15m|1m-to-close|markov|-0.350|-0.674|-0.783|-96.55%|-98.55%|-99.09%|
|15m|1m-to-close|time-of-week|-0.395|-0.693|-0.792|-98.07%|-99.20%|-99.51%|
|15m|1m-to-close|btc-state|-0.329|-0.623|-0.743|-96.20%|-97.76%|-92.36%|
|15m|5m-after-open|market|0.071|—|—|0.20%|0.00%|0.00%|
|15m|5m-after-open|brownian|0.006|-0.002|-0.026|91.06%|28.15%|-29.94%|
|15m|5m-after-open|markov|-0.016|-0.045|-0.090|-42.69%|-76.91%|-93.06%|
|15m|5m-after-open|time-of-week|-0.026|-0.064|-0.135|-89.95%|-98.65%|-99.95%|
|15m|5m-after-open|btc-state|-0.040|-0.072|-0.129|-92.55%|-98.01%|-99.79%|
|15m|5m-to-close|market|-0.126|—|—|-0.93%|0.00%|0.00%|
|15m|5m-to-close|brownian|-0.005|-0.049|-0.096|-28.36%|-70.45%|-77.82%|
|15m|5m-to-close|markov|-0.067|-0.176|-0.295|-99.93%|-100.00%|-100.00%|
|15m|5m-to-close|time-of-week|-0.064|-0.174|-0.291|-99.92%|-100.00%|-100.00%|
|15m|5m-to-close|btc-state|-0.081|-0.191|-0.310|-99.97%|-100.00%|-100.00%|
|1h|1m-to-close|market|0.861|—|—|0.01%|0.00%|0.00%|
|1h|1m-to-close|brownian|-0.077|-0.077|-0.052|-8.15%|-6.79%|-4.65%|
|1h|1m-to-close|markov|-0.906|-0.909|-0.914|-68.17%|-68.12%|-68.43%|
|1h|1m-to-close|time-of-week|-0.932|-0.934|-0.937|-78.81%|-78.78%|-78.90%|
|1h|1m-to-close|btc-state|-0.932|-0.933|-0.934|-78.77%|-78.38%|-75.17%|
|1h|5m-after-open|market|-0.177|—|—|-0.01%|0.00%|0.00%|
|1h|5m-after-open|brownian|0.033|0.009|0.007|16.12%|11.10%|-3.93%|
|1h|5m-after-open|markov|-0.034|-0.039|-0.082|-18.87%|-25.16%|-19.37%|
|1h|5m-after-open|time-of-week|-0.066|-0.086|-0.145|-41.58%|-50.48%|-58.68%|
|1h|5m-after-open|btc-state|-0.030|-0.051|-0.102|-24.16%|-36.47%|-44.92%|
|1h|5m-to-close|market|—|—|—|0.00%|0.00%|0.00%|
|1h|5m-to-close|brownian|0.171|0.080|-0.072|105.31%|7.44%|-15.19%|
|1h|5m-to-close|markov|-0.227|-0.473|-0.597|-93.68%|-97.50%|-98.73%|
|1h|5m-to-close|time-of-week|-0.266|-0.484|-0.605|-96.31%|-98.60%|-99.33%|
|1h|5m-to-close|btc-state|-0.282|-0.505|-0.622|-96.85%|-98.75%|-99.32%|
|1h|midpoint|market|0.216|—|—|0.06%|0.00%|0.00%|
|1h|midpoint|brownian|-0.045|-0.088|-0.116|-29.05%|-31.34%|-24.64%|
|1h|midpoint|markov|-0.093|-0.144|-0.228|-56.18%|-65.30%|-74.65%|
|1h|midpoint|time-of-week|-0.074|-0.117|-0.194|-53.64%|-66.37%|-79.28%|
|1h|midpoint|btc-state|-0.106|-0.172|-0.255|-68.36%|-76.53%|-84.02%|

## Kelly and Martingale sizing

Kelly is a stake-sizing rule, not a way to price a contract or create predictive edge. The table compounds only out-of-sample model forecasts in a separate $1,000 hypothetical account for each horizon/entry/model. Full Kelly is uncapped; quarter Kelly is capped at 1% of current bankroll. These results still depend on unverified historical fills and probability calibration.

|Horizon|Entry|Model|Full Kelly return|Full max drawdown|Quarter Kelly bets|Quarter return|Quarter max drawdown|
|---|---|---|---:|---:|---:|---:|---:|
|15m|1m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|15m|1m-to-close|brownian|-100.00%|100.00%|488|-26.56%|40.44%|
|15m|1m-to-close|markov|-100.00%|100.00%|594|-98.55%|98.55%|
|15m|1m-to-close|time-of-week|-100.00%|100.00%|663|-99.20%|99.20%|
|15m|1m-to-close|btc-state|-100.00%|100.00%|643|-97.76%|97.76%|
|15m|5m-after-open|market|0.00%|0.00%|0|0.00%|0.00%|
|15m|5m-after-open|brownian|-100.00%|100.00%|4074|28.15%|53.52%|
|15m|5m-after-open|markov|-100.00%|100.00%|4512|-76.91%|88.36%|
|15m|5m-after-open|time-of-week|-100.00%|100.00%|5615|-98.65%|99.10%|
|15m|5m-after-open|btc-state|-100.00%|100.00%|5301|-98.01%|98.26%|
|15m|5m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|15m|5m-to-close|brownian|-100.00%|100.00%|4129|-70.45%|87.82%|
|15m|5m-to-close|markov|-100.00%|100.00%|5688|-100.00%|100.00%|
|15m|5m-to-close|time-of-week|-100.00%|100.00%|5721|-100.00%|100.00%|
|15m|5m-to-close|btc-state|-100.00%|100.00%|5556|-100.00%|100.00%|
|1h|1m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|1m-to-close|brownian|-100.00%|100.00%|149|-6.79%|7.30%|
|1h|1m-to-close|markov|-100.00%|100.00%|126|-68.12%|68.12%|
|1h|1m-to-close|time-of-week|-100.00%|100.00%|166|-78.78%|78.78%|
|1h|1m-to-close|btc-state|-100.00%|100.00%|167|-78.38%|78.38%|
|1h|5m-after-open|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|5m-after-open|brownian|-100.00%|100.00%|506|11.10%|15.23%|
|1h|5m-after-open|markov|-99.34%|99.74%|620|-25.16%|35.84%|
|1h|5m-after-open|time-of-week|-100.00%|100.00%|757|-50.48%|54.94%|
|1h|5m-after-open|btc-state|-100.00%|100.00%|738|-36.47%|37.46%|
|1h|5m-to-close|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|5m-to-close|brownian|-100.00%|100.00%|468|7.44%|20.42%|
|1h|5m-to-close|markov|-100.00%|100.00%|724|-97.50%|98.17%|
|1h|5m-to-close|time-of-week|-100.00%|100.00%|816|-98.60%|98.68%|
|1h|5m-to-close|btc-state|-100.00%|100.00%|807|-98.75%|98.81%|
|1h|midpoint|market|0.00%|0.00%|0|0.00%|0.00%|
|1h|midpoint|brownian|-100.00%|100.00%|585|-31.34%|42.89%|
|1h|midpoint|markov|-100.00%|100.00%|696|-65.30%|69.51%|
|1h|midpoint|time-of-week|-100.00%|100.00%|794|-66.37%|68.39%|
|1h|midpoint|btc-state|-100.00%|100.00%|776|-76.53%|78.07%|

### Favorite-bet Martingale comparison

Each market's favorite is bet at the sampled quote. The capped Martingale doubles the cash stake after a loss up to $32, resetting after a win; it does not change the chosen side or improve the forecast.

|Horizon|Entry|Bets|Flat $1 net|Martingale net|Max stake|Max loss streak|Max drawdown|
|---|---|---:|---:|---:|---:|---:|---:|
|15m|1m-to-close|670|$0.49|$-1.49|$4.00|2|$7.29|
|15m|5m-after-open|5867|$-150.03|$-195.94|$32.00|6|$242.70|
|15m|5m-to-close|5867|$-186.98|$-188.22|$16.00|4|$200.28|
|1h|1m-to-close|167|$2.11|$2.11|$2.00|1|$2.15|
|1h|5m-after-open|821|$-1.55|$43.46|$32.00|7|$99.36|
|1h|5m-to-close|821|$-2.88|$-2.95|$4.00|2|$8.31|
|1h|midpoint|821|$-33.65|$-28.33|$16.00|4|$48.74|

## Coverage and exclusions

- Candidate windows: 10800; validated resolved markets: 9446.
- Metadata request errors: 0; price-history errors: 0; Binance candle request errors: 130; Coinbase candle request errors: 0. Coinbase fallback supplied the BTC series.
- Any window without resolved binary outcomes, matching Chainlink TWAP rule/source, published target/final values, or usable historical quotes is excluded and counted in the accompanying JSON.

## Interpretation

Use this pilot to check whether models add calibrated information to the market price, not to select a live betting rule. The 90-day sample contains about 12.9 weekly cycles, markets overlap in time, exchange spot is a proxy for Chainlink, and Data API history is not an order-book replay. Day-cluster bootstrap intervals are descriptive, not a guarantee of future performance. Do not infer a repeatable time-of-week edge or deploy Kelly from this sample alone.

- The best in-sample post-cost cell was 1h 5m-to-close brownian: 0.080 net per dollar over 468 bets at the 1.0¢ buffer (day-bootstrap 95% CI [-0.1698, 0.3919]). Its matched Brier-delta CI was [-0.0012, 0.0050]; at a 3¢ buffer net was -0.072. This is a post-hoc selection across many tests, not evidence of a repeatable edge.
- The highest capped-Martingale P&L cell was 1h 5m-after-open at $43.46 versus $-1.55 for flat $1 bets; it reached a $32.00 stake and $99.36 drawdown. This path-dependent comparison does not imply a positive expected value.

Martingale changes stake size, not the conditional expected value of a bet. Its capped doubling comparison is shown against flat $1 bets on the market favorite; it can create larger drawdowns and is not a signal.

## Reproduce

From this directory, run `py research_backtest.py --days 90 --fast-days 7 --end-utc "2026-12-22T06:00:00+00:00"` to recreate this window. Public responses are cached under `.cache/crypto-research/` and are excluded from Git. The script uses no credentials and never submits orders.

Sources: [Gamma market API](https://docs.polymarket.com/api-reference/markets/list-markets), [Polymarket token price history](https://docs.polymarket.com/api-reference/markets/get-a-tokens-price-history), [Binance public klines](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints), [Coinbase public candles](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles).
