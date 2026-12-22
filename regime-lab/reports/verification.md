# Verification — 2026-12-09

## Automated logic checks

`python -m unittest discover -s tests -v`: **17 tests passed**.

Coverage includes historical bucket availability, settlement-point exclusion, original live receipt-time checks, late-label purging, unchanged held-out predictions when future test labels/paths are mutated, insufficient-data behavior, normalized Markov transitions, binary-share Kelly sizing, fee/depth limits, raw provenance, import deduplication, unordered books, duplicate paper-entry prevention, cash reservation, split-payout settlement, settlement idempotence, stale/non-accepting-market rejection, heartbeat expiry and Natural Gas roll gating.

Fixtures are synthetic and isolated in temporary databases. They are not used for real strategy results.

## Local application checks

`python tests/smoke_server.py`: passed static assets, response security headers, read-only history/audit/source routes, a temporary collection session, explicit pause and cross-origin POST rejection. A request for `.env` returns 404.

`tests/ui_smoke.mjs`: passed using a DOM/canvas test harness and the running local APIs. Both assets, all three tabs, held-out replay, source links, archive detail, insufficient-data display and pause control were exercised without rendering-function errors. This is a DOM/API contract check, **not a visual browser-layout test**.

Live public requests returned independent Natural Gas Up/Down books and a published opening reference. Japan 225 was not listed for the current window; the application reported this as unavailable. There is no invented quote for that session gap.

## Research execution

The final initial run is `20261209T134813-351800`, with a frozen dataset, code/data hashes, metrics, models and held-out audit files under `reports/runs/`. Both assets evaluated successfully. The results do not establish an executable edge. See `feasibility.md` and the dashboard for source and inference limits.

The local server binds only 127.0.0.1:8766. No authenticated account requests, paid LLM calls, wallet signatures or live orders were made.
