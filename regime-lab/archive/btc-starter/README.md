# BTC Market Research Starter

A small, read-only project for learning with Bitcoin price history. The first version downloads daily BTC/USD candles from Coinbase Exchange's public market-data endpoint, saves a CSV, and writes a simple SVG chart. It does not connect to an account or place trades.

## Run it

From this folder:

```powershell
python fetch_btc.py
```

The script asks Coinbase for the most recent 90 days of daily candles and saves:

- `data/btc_usd_daily.csv` — one row per daily candle, with UTC timestamp, OHLC prices, and volume.
- `outputs/btc_usd_daily.svg` — a chart you can open in a browser or image viewer.

## What the fields mean

- **Open / High / Low / Close (OHLC):** prices during one daily interval.
- **Volume:** BTC traded during that interval on Coinbase Exchange.
- **Timestamp:** the start of the candle, in UTC.

This is exchange BTC/USD data, not Chainlink settlement data and not prediction-market data. It is enough to learn data loading, visualization, and time-series handling. A later prediction-market backtest will also need historical market prices, settlement outcomes, and fee assumptions.

## Learning roadmap

1. Download and inspect the CSV and chart.
2. Calculate simple returns and rolling volatility; explain each calculation.
3. Define a prediction target and a simple baseline.
4. Split data chronologically so future observations never enter training.
5. Simulate paper trades with explicit fees and compare against a baseline.
6. Add historical prediction-market data only after identifying a compatible source.
