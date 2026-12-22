# Data feasibility — 2026-12-09

## Verified public path

Unauthenticated requests succeeded for Gamma closed events, CLOB outcome order books and Data API v2 outcome-price history. Both supplied example markets resolved Down:

| Example | Published opening | Published final | Outcome |
|---|---:|---:|---|
| `japan225-updown-15m-1796793300` | 59346.02 | 59290.71 | Down |
| `natgas-updown-15m-1796793300` | 3.5829 | 3.5790 | Down |

These are public event metadata values, not independently decoded Chainlink reports. Raw responses in SQLite retain source URL, receipt time, response body and SHA-256. Original report observation timestamps cannot be verified from these fields alone.

The initial completed-window archive contained 76 Japan 225 windows and 331 Natural Gas windows, with 13,576 historical points. The most recent backfill retrieved up to 300 completed markets per asset; retained older windows explain the larger Natural Gas total. The first holdouts contained 22 Japan 225 and 100 Natural Gas windows, each spanning only two UTC days. Both combined forecasts had worse held-out Brier error than the market baseline. The daily-block uncertainty interval is withheld with fewer than five days.

No underlying-level forecast or executable trading edge has been established. Run outputs contain all metrics and assumptions; the dashboard charts the comparisons.

## Alignment and limits

- Slug suffix and event start/end define the 900-second window. Listing creation time is not the opening reference time.
- Both selected markets compare the specified Chainlink reference at start/end, with Up on equality. The inspected configuration does not enable TWAP.
- Japan's rules describe an index reference derived from Tokyo-listed constituents during open-market observations. It is not an arbitrary futures or exchange-web-chart quote.
- Natural Gas references rolling front-month Henry Hub futures. Contract-month/expiry/roll fields are required before treating underlying returns as a continuous series.
- Rules include unavailable-data and incorrect-price fallbacks. Published payouts are stored; boundary mismatches are flagged, not relabeled.
- Independent outcome asks can total more than $1. Midpoints, asks, last trades and underlying prices are distinct data types.

## Still unavailable

- Raw Chainlink intrawindow reports, original observation/valid-from timestamps and source market status.
- Verified stream IDs and history entitlement for both exact streams.
- Natural Gas contract month, expiry and roll verification; its forward paper entries stay blocked.
- Historical executable bid/ask depth and original quote arrival times. Historical profit curves assume ask markup and immediate settlement.
- A sufficiently long untouched holdout and independent forward paper observations.

Public discovery filters tried for `225.JP` and `NATGAS` returned no exact feed IDs. This does not prove the feeds are absent; it means the program cannot yet verify its mapping/entitlement. The dashboard therefore does not substitute a live underlying price.

## Sources checked

- [Japan event](https://polymarket.com/event/japan225-updown-15m-1796793300)
- [Natural Gas event](https://polymarket.com/event/natgas-updown-15m-1796793300)
- [Polymarket documentation index](https://docs.polymarket.com/llms.txt)
- [Prices and order books](https://docs.polymarket.com/market-data/prices-order-books.md)
- [Historical token prices](https://docs.polymarket.com/api-reference/markets/get-a-tokens-price-history)
- [Fees](https://docs.polymarket.com/trading/fees.md): supported per-share fee = market-supplied rate × p × (1−p). Missing/unsupported parameters block paper sizing.
- [Reference streaming and authentication](https://docs.polymarket.com/market-data/realtime-data.md): the PolyBolt Chainlink path requires global CLOB credentials and Chainlink Data Streams credentials. Public CLOB books are a separate data surface.
- [Chainlink futures report schema v14](https://docs.chain.link/data-streams/reference/report-schema-v14)
- [Japan reference stream](https://data.chain.link/streams/225.jp-jpy-equityprice-streams)
- [Natural Gas reference stream](https://data.chain.link/streams/natgas-usd-futuresprice-streams)

## Next milestone

Collect prospective books over several sessions; quantify gaps and fills. Add a verified underlying provider with exact report timestamps and roll metadata before asset-price strategies. Evaluate changes on new future data. LLM commentary, if added, should explain recorded evidence and never invent forecast inputs.
