# BTC 15-minute Kaggle dataset: exploratory backtest

## Data

- Source file: the attached Kaggle `data.csv` market-history export.
- Rows in file: 134,205 across 8,950 event slugs.
- Applied the notebook's data cleaning: remove markets with a 0.50 Up quote at minute 14 and discard rows at/after minute 15. This removed 31 event slugs and left 133,739 rows, matching the notebook's displayed row count.
- One observation per event was selected at the first available sample at or after five minutes from the market's start.
- Markets were sorted by start time. The first 70% (6,243 markets) formed the training period; the final 30% (2,676) were the chronological holdout, from 2025-11-17 19:45 UTC through 2025-12-15 19:00 UTC.
- `p` is treated as the Up contract quote and `outcome` as the resolved winner, consistent with the notebook's interpretation.

## Holdout results

| Signal | Markets | Direction accuracy | Gross P&L per share | Gross P&L per trade |
| --- | ---: | ---: | ---: | ---: |
| Always Up | 2,676 | 50.15% | +$28.07 | +$0.0105 |
| Always Down | 2,676 | 49.85% | -$28.07 | -$0.0105 |
| Buy the side priced at 50¢ or higher at entry | 2,676 | 70.29% | -$6.25 | -$0.0023 |
| Prior same-UTC-hour majority, trained on first 70% | 2,676 | 50.26% | -$5.34 | -$0.0020 |

For the Up quote, Brier score on the holdout was 0.1905. The holdout Up outcome rate was 50.15%; the mean Up quote at entry was 49.10%.

The UTC-hour Up rates ranged from 38.4% to 59.8% in this holdout, with roughly 109–112 markets per hour. That spread is descriptive: selecting an apparently strong hour after looking at the same period would overfit, and the prior-hour-majority rule did not improve holdout results.

## What this does and does not show

The favorite-price rule chose the eventual winner often, but its average entry price was too high for positive gross P&L in this sample. Always-Up's roughly one-cent gross result is small and not robust evidence of an edge; it excludes fees, bid/ask spread, slippage, and execution constraints. Quotes in the file are snapshots, not guaranteed fill prices.

This CSV has no BTC price series or comment data. I therefore did **not** test momentum, mean reversion, moving averages, BRTI/Chainlink features, or chat sentiment. The current local sample database also has no BTC observations. All Kaggle outcomes here are from 2025, before Polymarket's August 2026 move to Chainlink TWAP resolution, so they do not validate strategies for today's settlement rule.
