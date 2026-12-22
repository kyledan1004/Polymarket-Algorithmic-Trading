# Implementation and Learning Plan

This plan keeps the project small at first. Finish and understand one milestone before moving on.

## Stage 1 — Make the current tracker dependable

**Build:** a reliable command that downloads completed BTC/USD daily candles, validates them, saves CSV, and writes the chart.

**Learn:** HTTP requests, JSON, rows and columns, CSV, UTC timestamps, error handling, and file paths.

**Review together:** run the command, inspect the first and last few CSV rows, open the SVG, and explain the OHLCV fields.

## Stage 2 — Build a useful history and explore it

**Build:** bounded downloads for multiple years, duplicate/missing-date checks, derived daily returns, rolling volatility, and plots.

**Learn:** pandas (if introduced), percent change, rolling windows, summary statistics, and why missing data must be visible.

**Review together:** manually calculate one return and one rolling statistic and compare them with the program output.

## Stage 3 — Create a simple forecast experiment

**Build:** next-day up/down target, a naive probability baseline, and one logistic-regression model.

**Learn:** target labels, features, train/validation/test splits, class probabilities, Brier score, log loss, and calibration.

**Review together:** trace a sample prediction to confirm all its inputs existed before the outcome.

## Stage 4 — Backtest only after forecast evaluation

**Build:** a paper-only strategy simulation after selecting one prediction-market contract and obtaining historical odds/quotes, resolved outcomes, fee rules, and timestamps.

**Learn:** implied probabilities, decision thresholds, simulated fills, fees, slippage, drawdown, and uncertainty.

**Review together:** inspect individual simulated decisions and reproduce net P&L for a few rows by hand.

## Working agreement with the coding assistant

- Ask it to explain before adding abstractions or dependencies.
- Ask it to make one stage-sized change at a time.
- Have it show the changed files and exact run command after each stage.
- Review data and logic before moving to the next stage.
- Keep the system read-only; use no API credentials in the initial stages.
