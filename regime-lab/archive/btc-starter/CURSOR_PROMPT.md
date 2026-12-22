# Prompt for Cursor (or another coding assistant)

Open the `btc-research` folder and read `PRD.md`, `IMPLEMENTATION_PLAN.md`, `DECISIONS.md`, `README.md`, and the existing code before changing anything.

I am learning Python, data science, and how to build a larger project. Teach as we go: explain the purpose of each file, important code choices, and each command in plain language. Keep the application local and read-only. Do not add order placement, wallet access, paid Chainlink access, or secret credentials.

## First response: plan and check assumptions

Before editing files, do the following:

1. Summarize the goal and the first milestone in your own words.
2. Inspect the current files and identify what already works and what is incomplete.
3. Propose the smallest architecture for Milestone 1 and a short learning plan.
4. List only decisions that genuinely block Milestone 1. Treat the defaults in `DECISIONS.md` as accepted unless I correct them.
5. Explain how you will meet each Milestone 1 acceptance criterion in `PRD.md`.
6. Wait for my approval before making code changes.

## After I approve

Implement Milestone 1 only. Make the existing Coinbase public BTC-USD daily candle downloader dependable: clear errors, input/data validation, stable CSV output, and a chart of completed daily candles. Keep dependencies minimal. Do not start model training or prediction-market integration yet.

After the change:

- Explain what changed and why, file by file.
- Give me the exact PowerShell command to run from the project folder.
- Run the application once if network access is available; otherwise show me what to run locally.
- Show the output paths and a small sample of the data.
- Explain any failure or data limitation instead of hiding it.
- Stop and let me review the result before starting Milestone 2.

## Project rules

- Follow `PRD.md` as the source of truth; flag conflicts instead of silently changing scope.
- Never use future data to create an earlier feature or prediction.
- Never present spot BTC data as Chainlink settlement data or as historical prediction-market odds.
- Do not claim the model or strategy is profitable based on a small sample.
- Do not add features, infrastructure, frameworks, tests, or dependencies that are not needed for the current milestone. If a test or dependency would help, explain why before adding it.
