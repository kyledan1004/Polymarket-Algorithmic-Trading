## Public data update

The monitor now displays CLOB best asks in cents, best bids, book timestamps, and Polymarket's published priceToBeat. Coinbase/Binance spot remains separately labelled. Past markets include published opening/final values and resolved winners; closed markets are explicitly queried. Load history downloads both outcome series from Data API v2 and saves raw source responses in public_responses. Download JSON from the dashboard for selected markets. One-minute history may expire; empty responses are unavailable data. Historical settlement points must be excluded from predictive features. No credentials are read by this public collector.

# BTC / Polymarket 15-minute monitor and strategy lab

## Authenticated TWAP recorder

`collect_twap.py` records the documented PolyBolt BTC/USD 60-second Chainlink
TWAP stream into the existing SQLite database, in separate `twap_messages` and
`twap_points` tables. Existing `samples` rows are preserved. It records exact
decimal prices, provider observation times, local receipt times, connection start
times, sequence numbers, and whether a point came from a historical snapshot.
Snapshots received later must not be treated as data known earlier in a backtest.

1. Install Python 3.10+ and run `py -m pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and fill the four credentials locally.
3. Run `py collect_twap.py`. Stop with Ctrl+C.

The recorder runs independently of the browser until stopped, as long as the
laptop is awake and connected. This is opt-in; the existing monitor still collects
only while visible. The recorder does not place orders. Its authenticated connection
has not yet been verified with account credentials. It is not yet connected to the
dashboard's target display. The legacy TWAP recorder is separate; public market metadata now supplies the target. The old target status was
unavailable. A recorded price at or near a boundary is not automatically a verified
market target; it must be matched against that market's published rules and values.

Credential configuration is excluded from Git. Never publish `.env`.
Reference: https://docs.polymarket.com/market-data/realtime-data

## Data interpretation and known limitations

- Up/Down percentages are Gamma contract-price snapshots, not BTC percentage moves
  or executable ask prices. Their update timestamps are currently unknown.
- Exchange change is a percentage relative to an exchange opening candle, not the
  official Polymarket target. New samples require the same exchange for both values
  and an exact window timestamp. Older saved proxy rows have not been revalidated.
- Capture timestamps are local receipt/poll timestamps, not provider observation
  timestamps. The table now displays these explicitly in UTC; old UI versions
  incorrectly formatted local time under a UTC heading.
- Daily Coinbase candles can provide longer-term features but cannot reconstruct
  15-minute targets or intrawindow execution prices.

A local read-only tool to monitor the current BTC 15-minute Up/Down market and explore historical strategies. It does not place orders.

## Run locally

1. Install Python 3.10 or newer.
2. From this folder, run `py server.py` on Windows (or `python3 server.py` on macOS/Linux).
3. Open <http://127.0.0.1:8765> for the live monitor or <http://127.0.0.1:8765/backtest> for the strategy lab.
4. Keep the monitor open and visible to collect live samples. Stop the local server by closing its terminal.

## Live data

- BTC spot uses Binance's public BTCUSDT ticker when available, with Coinbase's public BTC-USD ticker as fallback. Binance USDT is a USD proxy.
- BTC spot candle open is only a proxy for the current Polymarket Chainlink TWAP price-to-beat. The official 15-minute resolution uses the applicable 60-second Chainlink TWAP at the window boundaries.
- Up/Down best asks are read independently from public CLOB order books; Gamma supplies market identity and published target metadata. They are separate from the BTC spot series.
- Timestamped samples, source labels, and errors are saved in `samples.sqlite3`.
- Sampling runs approximately every five seconds while the page is visible.

## Strategy backtest

Open <http://127.0.0.1:8765/backtest>. Export the Kaggle notebook's `data.parquet` to CSV with `df.to_csv('/kaggle/working/market_history.csv', index=False)`, then load that CSV. The tool uses columns `t,p,outcome,event`, which match the notebook. It fetches public Coinbase 5-minute BTC-USD candles for those dates; alternatively, upload a BTC CSV with `timestamp,price` columns.

The tool compares always-Up and always-Down baselines, the Polymarket quote at entry, short-horizon momentum, mean reversion, and a UTC time-of-day baseline trained only on earlier markets. Optionally upload comments with `event,createdAt,body` fields for a basic chat keyword signal; only comments posted by entry time are used. It holds out the final chronological portion. Hypothetical P&L uses the sampled quote and a $1 payout, before spread, execution failures, fees, and slippage.

The notebook's sample period is from 2025, before Polymarket changed current crypto Up/Down resolution to Chainlink TWAP in August 2026. Its results are exploratory and do not establish an edge under today's rules. Public historical quote availability can be coarse for older markets.
