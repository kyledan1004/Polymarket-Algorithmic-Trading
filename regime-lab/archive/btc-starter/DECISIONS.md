# Decisions to Confirm Before Implementation

These are the current draft defaults. Change any that do not fit your goal.

| Decision | Draft default | Why it is a good starting point |
| --- | --- | --- |
| First asset | Bitcoin (BTC) | Matches the idea and keeps the data problem focused. |
| First price source | Coinbase Exchange public BTC-USD candles | Free, no API key, straightforward historical OHLCV. |
| First frequency | Daily | Easier to inspect and avoids starting with high-frequency noise. |
| First deliverable | Local CSV plus SVG chart | Simple to run and inspect without building a web app. |
| Model target | Next completed daily close is above today's close | Clear binary target for a beginner forecast exercise. |
| Initial model | 50/50 baseline, then logistic regression | Makes model value measurable against a simple reference. |
| Backtest stage | Paper-only and later | Requires historical market quotes and venue fee rules, not only BTC candles. |
| UI | No dashboard yet | First prove the data and calculations; add a UI if it helps later. |
| Trading | Never in this project version | Explicitly out of scope. |

## Decisions to revisit before the prediction-market stage

1. Which exact BTC prediction market question/contract should be studied?
2. What is its resolution source, observation window, and cutoff timestamp?
3. Can historical quotes and outcomes be obtained for that same market?
4. Which fee schedule, spread, and slippage assumptions apply?
