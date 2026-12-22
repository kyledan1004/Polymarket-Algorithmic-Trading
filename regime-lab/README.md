# Regime Lab

A working local research dashboard for **Japan 225 and Natural Gas 15-minute Polymarket markets**. It archives public data, compares interpretable forecasts, shows bounded expert discussions, and maintains a separate prospective paper ledger. No wallet connection or real orders.

## Run it

Requires Python 3.11+. The application uses only the standard library. No installation or API credentials are needed for the implemented public-data features.

```powershell
cd C:\Users\KyleD\Documents\Codex\2026-12-08\wha\polymarket-proj
python run.py serve
```

If Python is not on PATH on this laptop:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" run.py serve
```

Open **http://127.0.0.1:8766**. The older BTC project uses a different port. `start.ps1` is another launcher. Ctrl+C stops a server started in your terminal.

Keep the dashboard visible to collect. Hiding or closing it stops collection after the current request / heartbeat timeout (about 20 seconds). Pause/resume controls are on the dashboard. The laptop must stay awake. A manually started backfill/evaluation job continues independently within its runtime cap.

## What is built

- **Live desk:** both outcome books sampled about every five seconds, independent bid/ask/spread/depth, source and receipt timestamps, published opening reference, and explicit unlisted-window errors. No exchange-price stand-in for Chainlink.
- **Strategy lab:** trend, reversion and three-state Markov experts; validation-weighted supervisor; risk reviewer. Discussions are deterministic auditable calculations every 30 seconds, not LLM conversations. No model/API credits are used.
- **Evaluation:** chronological train/validation/test, late-resolution purging, expanding walk-forward checks, Brier score, log loss, accuracy, calibration bins/ECE, and a market-price baseline.
- **Historical scenarios:** fee/slippage/assumed-ask sensitivity and fractional Kelly versus flat staking and no bet. These are illustrative because old executable books, original arrival times and settlement cash delays are unavailable.
- **Prospective paper ledger:** one entry opportunity at +5 minutes, quarter Kelly, at most 1% of available cash, a three-point probability haircut, minimum edge, spread/freshness checks, best-ask size cap and minimum quantity. Open stakes remain reserved until published resolution.
- **Archive:** past windows, published opening/final values, outcomes, historical observations, raw response links and hashes. Table times are UTC.

## What the models mean

The experts model **Polymarket contract prices**. “Bullish” means estimated Up probability above 55%; “bearish” below 45%; otherwise neutral. Markov estimates transitions between those probability states, not the future underlying index/futures level.

Trend extends recent three-minute Up-price drift; reversion subtracts it. Both are calibrated on training data. Markov uses minute-to-minute transitions from completed training windows. Validation Brier scores set supervisor weights. Agreement is not evidence of profitability.

**Underlying-price strategies remain unfinished.** Raw Chainlink intrawindow reports, exact observation timestamps, and futures contract-month/expiry/roll data have not been obtained. This version cannot honestly test asset-price moving averages, estimate an underlying price target, or claim every price reproduces Polymarket's live underlying chart. Natural Gas forward paper entries are blocked while roll metadata is unverified. Historical Natural Gas forecasts remain exploratory.

## Data and reproducibility

`data/research.sqlite3` contains immutable public responses, normalized markets, historical prices, live books, discussions and paper entries. Records link to source response IDs and SHA-256 hashes. Preserve this file to retain your data and ledger.

Gamma supplies markets, rules, published boundary references and resolved payouts. Public CLOB books supply each side's bid/ask and size; asks need not sum to $1. Data API v2 supplies historical outcome-price observations.

Historical settlement points (zero resolution) are excluded from features. A bucket is assumed available only after timestamp + bucket duration. Original arrival times are absent; results are historical reconstructions. Published fee parameters are also reconstructed, not a historical fee-change archive.

Each evaluation creates `reports/runs/<run-id>/` with:

- `report.json`: metrics, splits, scenarios, limits, config and code/data hashes;
- `dataset.json`: frozen evaluation input;
- `models.json`: fitted models for later observations;
- `<asset>-audit.jsonl`: held-out predictions, transcripts, timestamps and source IDs.

The dashboard uses `reports/latest.json`. Repeated tests on the same period are not independent evidence. Changes after viewing a test set need newly collected future data.

## Commands

```powershell
python run.py backfill       # bounded recent-history download
python run.py backtest       # evaluate local history; no download
python run.py status
python -m unittest discover -s tests -v
python tests/smoke_server.py # running server required; collects briefly, then pauses
```

Dashboard buttons run the same jobs. Do not start another CLI job during a dashboard job. Missing data is not converted into a zero price. Fully paginated imports can be reused; interrupted imports are retried.

## Credentials and next stage

**This version does not read .env** and needs neither Polymarket US keys nor Chainlink CRE credentials. Do not paste credentials into chat. These are different products from global CLOB/Data Streams.

The future Chainlink provider needs verified access to the exact feeds and their history. Polymarket's documented PolyBolt Chainlink integration uses global CLOB credentials plus a Chainlink Data Streams username; feed support and retention still require verification. No paid subscription or authentication was attempted.

See [reports/feasibility.md](reports/feasibility.md) for verified sources and gaps. Current evidence is a small, incomplete market sample, not an established executable edge.

The old BTC exercise remains in `archive/btc-starter/`; its Coinbase data is not used.
