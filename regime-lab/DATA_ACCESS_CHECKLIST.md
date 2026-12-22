# Current implementation status — 2026-12-09

The app needs no credentials and does not load .env. Public Gamma, historical outcome prices and CLOB books work. Raw Chainlink streaming/history is not implemented. Future PolyBolt Chainlink access requires global CLOB credentials plus a Data Streams username and verified feed support/retention. CRE identifiers and Polymarket US keys do not establish that access. No subscription is needed for this version.

## Earlier planning notes

# Data Access Checklist

Do this before paying for Chainlink access or asking the coding agent to build a real-data backtest.

## 1. Confirm the first instrument

Start with JAPAN225. Keep NATGAS as a later extension. Confirm the market's Rules each time; the event slug alone is not enough to establish the full settlement mechanics.

## 2. Polymarket public market data

- Public event/market data can be queried read-only; do not create CLOB trading credentials for this research project.
- Check that the API returns: event and market identifiers, Up/Down token IDs, start/end times, resolved outcome, and price history.
- Determine whether historical price history represents executable bid/ask quotes, midpoint, or last trade.
- If no historical quote sizes/best asks are available, collect public order-book snapshots prospectively and label any older backtest as non-executable/illustrative.

## 3. Chainlink Data Streams

- The report API requires Data Streams credentials and entitlement to the requested stream.
- Chainlink's docs announced the free tier would end on September 1, 2026; verify the current price and terms directly in the authenticated portal before paying.
- Ask/check: Does the plan include `225.JP/JPY` reports? Does it include `NatGas/USD-Streams-FuturesPrice`? How far back can reports be retrieved? What rate limits and retention apply?
- Do not assume that a public stream information page grants API access or unlimited historical reports.
- Keep credentials in a local ignored `.env` or OS environment only. Never paste them into chat, commit them, or put them into prompts sent to an AI agent.

## 4. No-access path

If paid access is not worthwhile:

1. Build and run the pipeline on a tiny visibly synthetic fixture.
2. Use publicly available Polymarket metadata and any legitimately accessible price/outcome history.
3. Start prospective timestamped collection of public quotes and any permitted Chainlink reports only if access exists.
4. Do not claim a historical Chainlink-aligned backtest until the source and timestamps are actually available.

## 5. Safe `.env` example (only when later required)

Use the exact credential variable names in the selected Chainlink SDK. Keep `.env.example` placeholders separate from `.env` real values, and ensure `.env` is in `.gitignore`. The current project should not include Polymarket `API_KEY`, `API_SECRET`, `API_PASSPHRASE`, private keys, or wallet secrets.
