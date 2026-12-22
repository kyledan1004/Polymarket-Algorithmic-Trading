# BTC, sports, and independent-market strategy research

Frozen data cutoff: 2026-12-22T15:15:00+00:00. Paper analysis only; no orders.

## Kaggle notebook audit

The supplied notebook's AUC claim does not measure return or profitability. Its rows are sorted by market ID and then timestamp before contiguous row folds are created, so the folds are not globally chronological; training can include later dates than validation rows from other markets. Validation-fold early stopping adds further tuning on the evaluation data. The notebook also does not replay executable asks, queue position, or measured fills.

Kaggle download was skipped: Public listing requires dataset subscription; version 4 archive is 42,575,579,775 bytes (about 42.6 GB), has CC BY-NC 4.0 terms, and kagglehub is not installed. No login, credentials, or large download was attempted.

## BTC versus sports

- BTC: BTC Brownian 1-hour / 5-minutes-to-close; 472 simulated post-cost trades. The model/entry cell was selected after inspecting the same sample.
- Sports: NBA/NHL late-game favorite, quote >= 75%; 50 threshold-qualified trades from 58 usable games on 6 dates.
- Matched daily observations: 6 (2026-12-16, 2026-12-17, 2026-12-18, 2026-12-19, 2026-12-20, 2026-12-21). Pearson correlation of daily mean per-bet returns: -0.152.
- Cointegration: not tested. Only 6 matched days; require at least 30.

The sports sample is only the existing six-day pilot; even a descriptive short-sample correlation is highly unstable and cannot show diversification. Cointegration is normally evaluated on aligned level series after checking integration/stationarity, not inferred from a handful of daily returns.

## Additional candidate: temperature-range bundle

Gamma Daily Temperature tag 103040; scanned 177 event groups from a 30-day window, validated 6 fully resolved partitions, and used 66 component markets. Coverage: 2026-12-20 through 2026-12-21. 171 groups were excluded because at least one range lacked a recent quote, so results are selected on quote completeness.
- Descriptive daily-return correlation with BTC: r=-1.000 across 2 matched days; with sports: r=1.000 across 2 matched days. These small, overlapping samples cannot establish low correlation or diversification.

For each complete event, the paper bundle buys one Yes share in every mutually exclusive temperature range one hour before resolution. Since exactly one range must settle Yes, the bundle pays $1 at resolution. Compare total estimated all-in cost with that $1 payout:

|Slippage buffer|Events|Positive after-cost bundles|Mean net P&L / bundle|Mean ROI / dollars spent|Day-bootstrap 95% CI|
|---:|---:|---:|---:|---:|---|
|1c|6|0|-0.152|-0.126|—|
|3c|6|0|-0.357|-0.259|—|

A positive result here is only a historical price-consistency signal, not a proven arbitrage: every Yes share must fill in the same event, and historical last prices do not establish asks, available depth, or simultaneous execution. Day-cluster intervals are omitted below 10 distinct settlement days; this screen has only two, so its apparent profitability is not statistically established.

The favorite benchmark's 66/66 wins are 11 dependent markets from each of only six event groups across two dates; 171/177 candidate groups were excluded for incomplete quote histories. This highly selected sample is not a credible estimate of a repeatable win rate.

### Temperature-market favorite benchmark

|Favorite threshold|Bets|Wins|Net P&L per share (summed)|Mean ROI / dollar|Day-bootstrap 95% CI|
|---:|---:|---:|---:|---:|---|
|75%|66|66|0.463|0.008|—|
|85%|66|66|0.463|0.008|—|
|95%|61|61|0.037|0.001|—|

## Conclusion

- The sports strategy has only a 6-day pilot and the BTC/sports overlap is therefore far below a useful sample for cointegration or reliable correlation inference.
- BTC Brownian 1h/5m-to-close was selected as the best cell after inspecting the same 90-day data; the comparison is exploratory and post-hoc.
- The temperature bundle lost after estimated costs in all six eligible events. The favorite-side benchmark's small positive paper return is based on only six quote-complete events and cannot be generalized.
- Weather ranges are dependent contracts within each event; uncertainty is clustered by calendar day and should not count each range as an independent experiment.
- Data API histories are not historical order books. Simulated costs and all fills are optimistic proxies, not evidence that orders could have executed.
- No model result is a betting recommendation; no orders or account funds are used.

No strategy in this comparison has a demonstrated, executable, repeatable edge. The observed BTC/sports relationship is too short to judge; the temperature bundle is unprofitable at the tested costs, and the temperature favorite result is too selected and small to trust.

## Reproducibility

From this directory run `py research.py --as-of 2026-12-22T15:15:00Z --weather-days 30 --max-weather-events 300`. Responses are cached in the existing BTC public-response cache; do not commit cached raw API files or third-party datasets.

Sources: [Gamma markets API](https://docs.polymarket.com/api-reference/markets/list-markets), [Polymarket price history](https://docs.polymarket.com/api-reference/markets/get-a-tokens-price-history), [Kaggle dataset](https://www.kaggle.com/datasets/marvingozo/polymarket-tick-level-orderbook-dataset).
