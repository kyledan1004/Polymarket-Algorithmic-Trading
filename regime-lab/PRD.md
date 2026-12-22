# Product Requirements Document: Polymarket Regime Research Lab

**Status:** Public-data version implemented; underlying-stream stage incomplete  
**Version:** 0.3  
**Updated:** 2026-12-09

## Implementation scope update

The runnable v0.1 app supports both families using real public Polymarket metadata, contract-price history and prospective books. The local dashboard, chronological evaluation, deterministic expert discussions and paper ledger are implemented. This is explicitly **contract-probability research**, not a completed underlying-price regime model.

The full underlying-report requirements below remain the next stage. Exact raw Chainlink report access and Natural Gas roll metadata are unavailable. The app does not substitute exchange prices or allow Natural Gas forward paper entries. See `README.md` for current behavior and `reports/feasibility.md` for verified sources.

Real public contract-price research is a documented refinement of the earlier sample-only fallback. Synthetic data is confined to software-test fixtures. Historical reconstruction and prospective paper execution are separately labeled and recorded.

## 1. Summary

Build a local, read-only research tool that studies 15-minute Polymarket Up/Down markets whose outcomes are determined from Chainlink Data Streams. The first candidate is Japan 225 (JAPAN225), with Natural Gas (NATGAS) planned after the shared pipeline works.

The tool will collect and align market and underlying-price observations, identify bullish/bearish/neutral conditions, compare simple statistical experts, and evaluate hypothetical decisions without placing orders. A later paper-only strategy may test a Kelly-based stake fraction after fees and execution constraints are modeled.

The project is intentionally staged. The first build must prove that the relevant historical data can be obtained and correctly aligned. If authenticated Chainlink history is unavailable or too costly, the app must clearly run in sample-data mode and must not present sample results as real backtest evidence.

## 2. User and learning goals

The user is a Python and data-science learner who wants to build a substantial project with an AI coding assistant while understanding the code. The product should teach:

- API access, event metadata, data storage, timestamps, and schema validation.
- Time-series features, descriptive analysis, and charts.
- Probability forecasts, calibration, and model comparison.
- Regime definitions, finite-state Markov chains, and walk-forward testing.
- Market microstructure limits, fees, simulated fills, and paper-only Kelly sizing.
- Modular software design, configuration, logging, and reproducibility.

The coding assistant should explain each milestone, not silently generate a large opaque system.

## 3. Market scope

### First instrument: JAPAN225

- Market family: Polymarket 15-minute Up/Down.
- Resolution reference: the corresponding Chainlink `225.JP/JPY` stream.
- Outcome target: at the end of a market's 15-minute window, Up if the closing reference is greater than or equal to the opening reference; otherwise Down. Confirm the exact wording in the Rules for each market before labeling it.
- First example event supplied by the user: `https://polymarket.com/event/japan225-updown-15m-1796793300`.

### Later instrument: NATGAS

- Market family: Polymarket 15-minute Up/Down.
- Resolution reference: `NatGas/USD-Streams-FuturesPrice` Chainlink Data Stream.
- Add only after JAPAN225 ingestion, event construction, and evaluation work.
- The stream tracks a rolling front-month futures contract and can jump when it rolls; preserve contract-month and expiry metadata and do not treat roll jumps as spot returns.
- First example event supplied by the user: `https://polymarket.com/event/natgas-updown-15m-1796793300`.

### Why start with JAPAN225

It avoids the additional front-month roll handling required for Natural Gas futures. It still has exchange-session breaks and requires accurate timezone/window handling, so those remain explicit data-quality tasks.

## 4. Goals

- Determine whether enough correctly timestamped data exists to support the proposed analysis before building expensive integrations.
- Build a traceable historical dataset that maps each market window to its Chainlink start/end reference and Polymarket outcome-token prices.
- Compare interpretable baselines and statistical regime models without future-data leakage.
- Measure forecasts with proper probability metrics and compare hypothetical decisions against market prices.
- Present model disagreement and uncertainty clearly.
- Run finite, reproducible, offline backtest batches that can finish unattended and produce a report.

## 5. Non-goals

- Live trading, order placement, wallet connection, deposits, withdrawals, or account-level access.
- Using Polymarket API credentials, wallet secrets, or private keys for public market-data retrieval.
- Unlimited autonomous loops or agents chatting indefinitely.
- Treating an LLM conversation, Markov prediction, regime label, or Kelly fraction as evidence of an edge by itself.
- Optimizing strategy parameters against the final holdout period.
- Combining Japan 225, Natural Gas, BTC, sports, and sportsbook odds in the first version.
- Making claims of guaranteed arbitrage, reliable profits, or personalized betting advice.

## 6. Data and source requirements

### Polymarket

- Use public read-only market/event metadata and market-price endpoints where available.
- Persist the event slug/ID, question, outcome-token IDs, open/end times, resolution text, outcome, retrieved timestamps, and source endpoint/version.
- For historical backtests, distinguish midpoint/last-trade history from executable bid/ask quotes. If only midpoint data is available, label P&L results illustrative and do not claim executable fills.
- Snapshot current bid/ask and available size during collection for forward data capture, if publicly accessible.

### Chainlink

- Store the stream ID, schema version, exact observation and validity timestamps, decoded underlying price, market status/freshness fields, and (for NATGAS) expiry/contract-month/roll fields.
- Align by the report's actual applicable timestamp window and the exact event start/end rule; do not join on rounded local time alone.
- Chainlink report endpoints require Data Streams credentials. Credentials belong only in a local ignored `.env` or OS environment and must never be pasted into the coding assistant/chat.
- If there is no access, create a data-provider interface and clearly marked synthetic fixtures. Synthetic data can exercise software, not evaluate predictive skill.
- Before any paid subscription, verify account price, allowed usage, historical retention, requested stream entitlement, and practical rate limits.

### Dataset schema (minimum)

- `event_id`, `slug`, `instrument`, `market_start_utc`, `market_end_utc`, `resolution_rule_version`
- `chainlink_start_price`, `chainlink_start_valid_from`, `chainlink_start_observed_at`
- `chainlink_end_price`, `chainlink_end_valid_from`, `chainlink_end_observed_at`
- `outcome_up`, `label_source`, `polymarket_up_token_id`, `polymarket_down_token_id`
- Timestamped price observations: `observed_at_utc`, `token_side`, `price_type` (bid/ask/mid/last), `price`, `size`, `source`
- `ingested_at_utc`, `data_quality_flags`; and for NATGAS, `contract_month`, `expiry_time`, `market_status`

Keep raw responses immutable; put normalized and derived data in separate locations. Preserve UTC timestamps and the original payload reference or hash for auditability.

## 7. Analysis and model requirements

### Baselines first

- Always report the unconditional training-set Up frequency and a 50/50 reference.
- Add simple momentum and mean-reversion experts only with features available by the decision time.
- Add a Markov model on a small, documented discrete state set (for example, recent return direction crossed with volatility bucket). Fit state thresholds and transition counts on training data only.
- Bullish/bearish/neutral are forecast summaries derived from probability and uncertainty, not labels assigned after seeing the result. Thresholds are configurable and fixed before the test period.

### Bounded multi-agent / expert design

- Use three independent, reproducible model modules at first: trend/momentum, mean-reversion, and Markov/regime.
- Each returns a structured record: probability Up, regime label, uncertainty/coverage, data timestamps used, model version, and short rationale generated from actual features.
- A supervisor combines calibrated probabilities using weights fit only on training/validation data and emits the final forecast plus disagreement range.
- Permit at most one reviewer/critique pass per market decision. It can flag data or logic issues but cannot invent inputs or change model outputs without a recorded rule.
- No continuous LLM-to-LLM chat. Every run has a fixed event range, model set, parameter budget, and runtime cap.
- Prefer deterministic statistical models for forecasts. If an LLM is used for explanation, keep it outside the numeric prediction path and log its prompt/model/version.

### Evaluation and leakage controls

- Use chronological walk-forward splits (train, validation, then later test windows); no random shuffle.
- Fit normalization, thresholds, state bins, and ensemble weights only on training/validation data available at that point.
- At decision time `t`, every feature, underlying report, market quote, and model fit must have timestamp `<= t`.
- Store prediction timestamp and target window separately. Exclude incomplete markets and ambiguous resolution cases.
- Report Brier score, log loss, calibration/reliability bins, ROC AUC only where appropriate, sample count, and baseline comparisons.
- Avoid repeatedly tuning on the final holdout. Record all attempted parameter trials to expose search bias.

## 8. Paper strategy and Kelly requirements (later phase)

- No simulated trade may use a price not available at the simulated decision time.
- Prefer an ask price for a hypothetical purchase plus a documented fill/size assumption; a midpoint is not an executable entry price.
- Model venue fees using the fee schedule applicable to the exact market and date. If unknown, run fee sensitivity scenarios and mark them assumptions.
- Include spread, slippage, rejected/no-fill cases, and data staleness. Display gross and net outcomes separately.
- For binary outcomes, compute Kelly from the model probability and net payout after costs; use only a configurable fractional Kelly and hard stake cap for paper scenarios. Show raw/full Kelly for educational comparison only, and never route this size to a live account.
- Do not report annualized returns from a short sample or use cumulative profit alone. Report drawdown, hit rate, average net return, calibration, number of resolved events, and uncertainty.

## 9. Architecture (target, incremental)

- `src/polymarket_research/`: application modules.
- `providers/`: read-only Polymarket and Chainlink adapters plus synthetic fixture provider.
- `storage/`: raw response archive and normalized DuckDB/Parquet or CSV tables; choose the lightest option after assessing data volume.
- `features/`: timestamp-safe features and regime-state construction.
- `models/`: baseline, momentum, mean-reversion, Markov, and ensemble.
- `backtest/`: event-time simulator, fees, slippage, paper Kelly sizing, metrics.
- `reports/`: timestamped charts, data-quality summary, model comparison, and run manifest.
- `config/`: non-secret configuration; `.env.example` only if required; real `.env` ignored by version control.

Do not implement the full target architecture in one pass. Begin with a data feasibility report and a small offline vertical slice, then add one module at a time.

## 10. Milestones and acceptance criteria

### M0 — Feasibility and design (first)

- Inspect the two example markets and their Rules/resolution timing.
- Confirm exact Chainlink stream IDs/schema and whether account access is needed for each.
- Confirm which Polymarket public endpoints can provide metadata, token IDs, outcomes, and historical prices.
- State whether historical executable quotes are available; if not, define a prospective snapshot collector.
- Produce an architecture and bounded overnight work plan before changing code.

### M1 — Offline vertical slice

- Project runs without API keys using a small, visibly synthetic fixture set.
- A market window, underlying start/end observations, outcome label, and market quote can be joined and validated.
- A chart shows the underlying reference, decision point, market price, and resolution.
- The report distinguishes fixture data from live/historical provider data.

### M2 — Read-only data ingestion

- Public Polymarket market metadata/outcome-price ingestion works without private CLOB credentials.
- Chainlink connector works only when user has verified subscription/entitlement and has placed credentials locally.
- Each row passes required timestamp/schema/data quality checks and failed rows are quarantined with reasons.
- Existing BTC starter code is not used as proxy truth for these instruments.

### M3 — Baselines and regime evaluation

- Baseline, trend, mean-reversion, Markov, and simple ensemble run over a fixed chronological range.
- For each forecast, an audit record lists the exact as-of time and source rows used.
- The run produces metrics, reliability plots, regime frequencies, confusion counts, and an experiment manifest.
- All transformations are trained without future information.

### M4 — Paper-only strategy sweep

- A finite parameter grid and event range are specified in config; run terminates and records duration.
- Backtest requires time-stamped quotes, labels, and fee assumptions; it refuses to claim executable results from midpoint-only history.
- Kelly variants are fractional and capped, paper-only, and compared with no-Kelly/flat-size baselines.
- Results include net costs, drawdown, exposure, sample counts, uncertainty, and a statement of data limitations.

## 11. Overnight run behavior

- Overnight means a finite batch of simulations on already available local data, not autonomous perpetual coding or live data collection.
- A run manifest records code version, config, data file hashes/range, strategies, seed, start/end time, and outcomes.
- Hard caps: fixed dataset, fixed strategy count/parameter grid, maximum runtime and memory, no network by default, no account credentials required.
- Write reports to a new run-specific output directory; do not overwrite raw data or prior runs.
- On missing/incompatible data, stop with a clear report rather than inventing data or proceeding with silent assumptions.

## 12. Key risks and gates

- Chainlink Data Streams is a paid/entitlement-gated dependency in the current period. Chainlink's changelog announced free-tier access would end on September 1, 2026. Verify live terms before paying.
- Japan 225 data has market-session gaps and JST/UTC/ET conversion risks.
- NATGAS is a futures stream with front-month roll changes, market-status fields, and beta/entitlement constraints.
- Short 15-minute binary markets are noisy; apparent forecast advantage can be overfit or erased by fees/spread.
- Polymarket price history may be a midpoint/last price without historical ask size, preventing realistic historical execution simulation.
- Multi-agent complexity increases compute, cost, and overfitting. Start with deterministic models and a fixed number of agents/rounds.

## 13. Success measures

- A complete, auditable event dataset can be constructed or the access/data gap is clearly documented.
- The learner can explain the label, timestamps, feature cutoff, baseline, Markov transition calculation, and fee/Kelly assumptions.
- Forecasts are evaluated chronologically against baselines and proper probability metrics.
- A finite overnight run reproducibly produces a report and stops without network access or human intervention.
- The application remains read-only and never claims guaranteed or proven profitability.
