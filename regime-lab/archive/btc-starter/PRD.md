# Product Requirements Document: BTC Research Lab

**Status:** Draft for review  
**Owner:** Project author  
**Version:** 0.1  
**Last updated:** 2026-12-09

## 1. Product summary

BTC Research Lab is a local, read-only learning project for exploring Bitcoin price data, building simple probability forecasts, and later testing whether a forecast would have been useful in a prediction market. It is designed to teach data science and software engineering by building a real, staged application with an AI coding assistant.

The project begins with free BTC/USD daily candles from Coinbase Exchange. It will not place trades. The first milestone is to make data collection repeatable and understandable. Forecast evaluation and prediction-market backtesting come later, only when the needed historical data is available.

## 2. Problem and learning goals

The author wants a guided, hands-on way to learn Python, APIs, time-series data, data validation, visualization, probability modeling, and honest backtesting. A large arbitrage bot is too much to build as a first step, and ordinary Bitcoin candles alone cannot prove that a prediction-market strategy would have made money.

The project should produce a working artifact at each stage while making the author understand the code and assumptions well enough to change it without relying entirely on AI.

## 3. Intended user

One learner running the project locally on Windows, using Cursor or another coding assistant. The user is new to building larger software projects and wants explanations while implementing.

## 4. Product principles

- Read-only: no account access, order placement, wallet connection, or trade execution.
- Secrets are unnecessary for the initial BTC data source. Never ask the user to paste credentials into chat.
- Reproducible: every downloaded row has a timestamp and source; raw data is kept separate from derived results.
- Time-aware: no future observations may be used to create features or train a model for an earlier prediction.
- Honest: distinguish spot-price forecasting from prediction-market trading, and show uncertainty and data limitations.
- Incremental: implement one small milestone at a time and explain files, concepts, and commands.

## 5. Scope

### In scope

#### Milestone 1 — Data tracker (current)

- Fetch BTC/USD daily candles from Coinbase Exchange's public market-data API without credentials.
- Save a timestamped CSV with open, high, low, close, and volume.
- Exclude the current incomplete daily candle.
- Create a readable chart and report the downloaded date range and row count.
- Handle HTTP errors, empty responses, and malformed records with clear messages.
- Keep source data and generated outputs in separate folders.

#### Milestone 2 — Explore the series

- Extend the history beyond the initial 90-day sample through bounded requests that respect the provider's candle limit.
- Inspect missing dates, duplicate rows, ordering, and data types.
- Calculate daily returns and rolling volatility as derived columns, explaining the formulas.
- Plot price, returns, and volatility; label all time zones and units.

#### Milestone 3 — Forecasting exercise

- Define a simple target: whether the next completed daily BTC/USD close is above the current completed daily close.
- Build a transparent baseline before using more complex models.
- Compare a 50/50 probability baseline with a simple logistic-regression model using only lagged information.
- Evaluate on a chronological holdout set and report Brier score, log loss, calibration, and sample counts. Do not shuffle time-series rows.
- Keep model fitting, prediction time, and target time explicit so future data cannot leak into features.

#### Milestone 4 — Prediction-market paper backtest (later)

- Add historical Polymarket market prices and resolved outcomes only after selecting a specific BTC market and confirming a usable public historical source.
- Match a market's exact question, threshold, window, and settlement rule to the underlying data. Flag uncertain matches instead of silently accepting them.
- Simulate hypothetical decisions only; never submit orders.
- Use the price available at the simulated decision time, not a later or closing price.
- Include venue-specific fees, spread, and a configurable slippage assumption. Show gross and net results separately.
- Compare against a no-edge baseline and report the number of opportunities, missing data, and uncertainty. Do not call an opportunity guaranteed arbitrage.

## 6. Out of scope

- Live trading, auto-betting, order placement, wallet or exchange account integration.
- Sports markets, sportsbook odds, Kalshi integration, cross-venue arbitrage, and pairs trading in the initial project.
- Claims of profitability or personalized betting recommendations.
- Deep learning before simple baselines and time-safe evaluation are understood.
- Paid Chainlink Data Streams access for the first milestones.

## 7. Data requirements

### Initial source

- Provider: Coinbase Exchange public market-data API.
- Product: `BTC-USD`.
- Interval: one day (86,400 seconds).
- Fields: UTC candle start, Unix timestamp, open, high, low, close, volume in BTC.
- Authentication: none for this public endpoint.
- Initial sample: most recent 90 completed daily candles.

### Data quality rules

- Preserve provider timestamps as UTC; do not silently convert to local time.
- Sort oldest to newest and deduplicate by candle timestamp.
- Exclude the candle whose start is the current UTC day boundary because that candle is incomplete.
- Record source, product, interval, retrieval time, and schema in a small metadata file or equivalent log.
- Missing dates are reported, not filled with fabricated prices.
- Coinbase spot prices are not Chainlink settlement prices or prediction-market quotes. Any future comparison must disclose the source mismatch and confirm the market's resolution rules.

## 8. User workflow

1. Open the project folder in Cursor.
2. Run one documented command to fetch or refresh market data.
3. Open the chart and CSV to inspect real observations.
4. Follow a short explanation of what each file and field means.
5. Proceed to the next milestone only after the current milestone runs and its outputs are reviewed.

## 9. Functional requirements and acceptance criteria

### M1 acceptance criteria

- A new learner can run the documented command from the project root on Windows with Python installed.
- No API key, paid account, trading account, or extra package is needed for the initial download.
- A successful run saves a non-empty CSV and chart and prints the date range and row count.
- The CSV has the documented columns, valid numeric OHLCV values, UTC timestamps, ascending time order, and unique timestamps.
- The most recent row is a completed daily candle; the current incomplete candle is excluded.
- A failed request produces a clear error and does not silently replace valid existing data with an empty file.
- The code and README explain that Coinbase spot history is an educational proxy and not a prediction-market settlement record.

### M2 acceptance criteria

- Multiple bounded API requests can build a multi-year daily data set without exceeding the provider's per-request candle limit.
- Re-running the fetcher does not create duplicate rows.
- Derived return and volatility columns can be independently checked from the documented formulas.

### M3 acceptance criteria

- A chronological train/validation/test split is visible and reproducible.
- Every feature for date *t* uses only information available by date *t*.
- Metrics are reported against a baseline with sample counts; a single accuracy score is not presented as proof of predictive edge.
- No data is shuffled across the time split.

### M4 acceptance criteria

- A hypothetical fill is only counted when the market quote was available at the decision timestamp and the market mapping is reviewed.
- Fees and slippage are included in net results and their assumptions are displayed.
- No authenticated account credentials or order-placement endpoints are used.

## 10. Non-functional requirements

- Python 3.11+ preferred; confirm the installed version before adding version-specific syntax.
- Keep dependencies minimal and list each dependency with its purpose.
- Use clear module and variable names, small functions, and beginner-friendly comments where they teach a non-obvious idea.
- Provide actionable error messages and a README with setup, run, output, and troubleshooting steps.
- Do not commit secrets, credentials, or large generated data files accidentally.

## 11. Risks and open questions

- The first 90 days are enough to inspect a time series but too little for a credible model evaluation; expand history before the model milestone.
- Public exchange data may be incomplete for quiet intervals, and Coinbase candle history has a per-request cap.
- A forecast of BTC spot direction is not evidence that a prediction-market contract is mispriced.
- Historical market quotes may be unavailable, incomplete, or use settlement definitions that differ from the spot-price source.
- Before M4, choose one exact BTC prediction-market contract family and confirm market data and fees can be obtained historically.

## 12. Success measures

- The learner can explain the data fields, timestamp handling, return calculation, and chronological split.
- The data download can be reproduced and refreshed locally.
- Model results are compared with a baseline without future leakage.
- Any later paper backtest states its data limits, fee assumptions, and uncertainty clearly.
