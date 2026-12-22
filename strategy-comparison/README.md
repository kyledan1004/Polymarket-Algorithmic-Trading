# BTC, sports, and independent-market comparison

This study compares the existing BTC Brownian forecast with the late-game NBA/NHL
favorite pilot, then screens a structurally different Polymarket idea: buying a
one-share Yes bundle across every mutually exclusive daily-temperature range.
The bundle pays $1 only when all event ranges are complete and exactly one range
resolves Yes.

The supplied Kaggle notebook was audited but its dataset was not downloaded. The
public dataset listing says the archive is 42,575,579,775 bytes and CC BY-NC 4.0;
`kagglehub` is not installed and the dataset requires a Kaggle subscription. The
notebook's claimed AUC is not a P&L result, and its market-ID-first row ordering
means its contiguous row folds are not globally chronological.

Run from this directory:

```powershell
py research.py --as-of "2026-12-22T15:15:00Z" --weather-days 30 --max-weather-events 300
py -m unittest -v test_research.py
```

The script uses public Gamma and Polymarket price-history endpoints and reuses the
BTC research response cache. It never uses credentials, downloads the Kaggle
archive, or places orders. Historical last prices are not archived asks; the
1¢/3¢ slippage cases are only cost stresses. Weather outcomes within one city/day
are related, so confidence intervals cluster by resolution day; intervals are
omitted when fewer than 10 distinct resolution days are available.

See [report.md](report.md) for measured coverage, returns, uncertainty, and
limitations. The BTC/sports overlap currently consists of only six days; no
statistically credible cointegration or diversification claim can be made from
that sample.
