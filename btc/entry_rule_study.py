"""Time-ordered paper study for late BTC Up/Down entry rules."""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import research_backtest as btc  # noqa: E402

OUTPUT_JSON = ROOT / "entry_rule_results.json"
OUTPUT_REPORT = ROOT / "entry_rule_report.md"
TRAIN_DAYS = 28
EVALUATION_DAYS = 7
MIN_TRAINING_ROWS = 100
SLIPPAGE_CENTS = (1, 3)
FEATURE_NAMES = (
    "spot_gap_pct",
    "return_5m_pct",
    "sigma_1m_pct",
    "remaining_minutes",
    "above_target",
    "lag1_up",
    "lag2_up",
    "up_rate_20",
    "up_rate_100",
    "lag_markov_probability",
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "brownian_probability",
)
ENTRY_RULES = {
    "1h_last5m": {"duration": 3600, "offset": 3300, "bucket": 300},
    "15m_last2m": {"duration": 900, "offset": 780, "bucket": 60},
}


def parse_datetime(value):
    parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def utc_day(timestamp):
    return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).date().isoformat()


def _lag_features(prior_markets):
    outcomes = [market["winner"] == "up" for market in prior_markets]
    if not outcomes:
        return {
            "lag1_up": 0.5,
            "lag2_up": 0.5,
            "up_rate_20": 0.5,
            "up_rate_100": 0.5,
            "lag_markov_probability": 0.5,
        }
    recent20 = outcomes[-20:]
    recent100 = outcomes[-100:]
    last_state = outcomes[-1]
    transitions = [
        following for previous, following in zip(outcomes, outcomes[1:])
        if previous == last_state
    ]
    return {
        "lag1_up": float(outcomes[-1]),
        "lag2_up": float(outcomes[-2]) if len(outcomes) >= 2 else 0.5,
        "up_rate_20": (sum(recent20) + 10) / (len(recent20) + 20),
        "up_rate_100": (sum(recent100) + 50) / (len(recent100) + 100),
        "lag_markov_probability": (sum(transitions) + 1) / (len(transitions) + 2),
    }


def build_observations(markets, candles, as_of, train_days=TRAIN_DAYS):
    as_of_timestamp = int(as_of.timestamp())
    window_seconds = train_days * 86400
    market_groups = defaultdict(list)
    for market in markets:
        market_groups[market["end"] - market["start"]].append(market)

    observations = []
    for rule_name, rule in ENTRY_RULES.items():
        duration = rule["duration"]
        resolved = sorted(
            (market for market in market_groups[duration]
             if market["settled_at"] <= as_of_timestamp),
            key=lambda market: market["settled_at"],
        )
        settled_at = [market["settled_at"] for market in resolved]
        for market in sorted(market_groups[duration], key=lambda item: item["start"]):
            entry = market["start"] + rule["offset"]
            if entry >= as_of_timestamp or market["settled_at"] > as_of_timestamp:
                continue
            left = bisect.bisect_left(settled_at, entry - window_seconds)
            right = bisect.bisect_left(settled_at, entry)
            prior = resolved[left:right]
            frame = btc.make_entry(
                market, candles, rule_name, rule["offset"], rule["bucket"])
            sigma = btc.realized_sigma_per_minute(candles, frame["timestamp"])
            remaining_minutes = (market["end"] - frame["timestamp"]) / 60
            brownian = btc.brownian_up_probability(
                frame["spot"], market["target"], sigma, remaining_minutes)
            market_probability = None
            if frame["up_quote"] is not None and frame["down_quote"] is not None:
                total_quote = frame["up_quote"] + frame["down_quote"]
                if total_quote > 0:
                    market_probability = frame["up_quote"] / total_quote
            spot_gap = (
                math.log(frame["spot"] / market["target"]) * 100
                if frame["spot"] is not None and market["target"] > 0 else None
            )
            return_5m = frame["return_5m"]
            hour_angle = 2 * math.pi * frame["hour"] / 24
            features = _lag_features(prior)
            features.update({
                "spot_gap_pct": spot_gap,
                "return_5m_pct": return_5m * 100 if return_5m is not None else None,
                "sigma_1m_pct": sigma * 100 if sigma is not None else None,
                "remaining_minutes": remaining_minutes,
                "above_target": (
                    float(frame["above_target"]) if frame["above_target"] is not None else None
                ),
                "hour_sin": math.sin(hour_angle),
                "hour_cos": math.cos(hour_angle),
                "weekday_sin": math.sin(2 * math.pi * frame["weekday"] / 7),
                "weekday_cos": math.cos(2 * math.pi * frame["weekday"] / 7),
                "brownian_probability": brownian,
            })
            if not all(features.get(name) is not None for name in FEATURE_NAMES):
                continue
            observations.append({
                "rule": rule_name,
                "duration": duration,
                "start": market["start"],
                "entry_timestamp": frame["timestamp"],
                "settled_at": market["settled_at"],
                "day": utc_day(frame["timestamp"]),
                "winner_up": market["winner"] == "up",
                "above_target": frame["above_target"],
                "market_probability": market_probability,
                "brownian_probability": brownian,
                "up_quote": frame["up_quote"],
                "down_quote": frame["down_quote"],
                "quote_age": frame["quote_age"],
                "fee_rate": frame["fee_rate"],
                "features": features,
            })
    return observations


def _model_probability(model, row):
    if model is None:
        return None
    return float(model.predict_proba([[
        row["features"][name] for name in FEATURE_NAMES
    ]])[0][list(model.classes_).index(True)])


def walk_forward_predictions(observations, as_of, evaluation_days=EVALUATION_DAYS,
                             training_days=TRAIN_DAYS, min_training_rows=MIN_TRAINING_ROWS):
    cutoff = int(as_of.timestamp())
    evaluation_start = cutoff - evaluation_days * 86400
    scored = []
    rule_names = sorted({row["rule"] for row in observations})
    for rule_name in rule_names:
        rule_rows = [row for row in observations if row["rule"] == rule_name]
        days = sorted({
            row["day"] for row in rule_rows
            if row["entry_timestamp"] >= evaluation_start
        })
        for day in days:
            day_start = int(dt.datetime.fromisoformat(day).replace(
                tzinfo=dt.timezone.utc).timestamp())
            train_start = day_start - training_days * 86400
            training = [
                row for row in rule_rows
                if train_start <= row["settled_at"] < day_start
            ]
            test_rows = [
                row for row in rule_rows
                if row["day"] == day
                and row["entry_timestamp"] >= evaluation_start
                and row["settled_at"] <= cutoff
            ]
            labels = [int(row["winner_up"]) for row in training]
            logistic = None
            tree = None
            if len(training) >= min_training_rows and len(set(labels)) == 2:
                training_x = [[row["features"][name] for name in FEATURE_NAMES]
                              for row in training]
                logistic = make_pipeline(
                    StandardScaler(),
                    LogisticRegression(C=0.1, max_iter=500, random_state=22),
                )
                logistic.fit(training_x, labels)
                tree = DecisionTreeClassifier(
                    max_depth=2, min_samples_leaf=40, random_state=22)
                tree.fit(training_x, labels)
            for row in test_rows:
                probabilities = {
                    "spot-side": (
                        1.0 if row["above_target"] is True
                        else 0.0 if row["above_target"] is False else None
                    ),
                    "brownian": row["brownian_probability"],
                    "brownian-value": row["brownian_probability"],
                    "lag-markov": row["features"]["lag_markov_probability"],
                    "logistic": _model_probability(logistic, row),
                    "shallow-tree": _model_probability(tree, row),
                    "market": row["market_probability"],
                }
                scored.append({**row, "probabilities": probabilities,
                               "training_rows": len(training)})
    return sorted(scored, key=lambda row: row["entry_timestamp"])


def _costs(row, slippage_cents):
    slippage = slippage_cents / 100
    return {
        "up": btc.fee_adjusted_cost(row["up_quote"], row["fee_rate"], slippage),
        "down": btc.fee_adjusted_cost(row["down_quote"], row["fee_rate"], slippage),
    }


def trade_for_signal(probability_up, costs):
    if probability_up is None or probability_up == 0.5:
        return None
    side = "up" if probability_up >= 0.5 else "down"
    probability = probability_up if side == "up" else 1 - probability_up
    cost = costs.get(side)
    if cost is None or probability <= cost:
        return None
    return side, probability, cost


def day_bootstrap_interval(rows, value_fn, min_days=10):
    if len({utc_day(row["start"]) for row in rows}) < min_days:
        return None
    return btc.daily_bootstrap_mean_interval(rows, value_fn)


def score_predictions(rows, slippage_cents):
    result = {}
    for model in ("spot-side", "brownian", "brownian-value", "lag-markov",
                  "logistic", "shallow-tree", "market"):
        usable = [row for row in rows
                  if row["probabilities"].get(model) is not None]
        if not usable:
            result[model] = {"n": 0, "trades": 0}
            continue
        labels = [float(row["winner_up"]) for row in usable]
        probabilities = [row["probabilities"][model] for row in usable]
        accuracy = statistics.mean(
            (probability >= 0.5) == bool(label)
            for probability, label in zip(probabilities, labels))
        metrics = {
            "n": len(usable),
            "accuracy": accuracy,
            "brier": statistics.mean(
                (probability - label) ** 2
                for probability, label in zip(probabilities, labels)),
            "up_rate": statistics.mean(labels),
        }
        trades = []
        for row, probability in zip(usable, probabilities):
            costs = _costs(row, slippage_cents)
            trade = (
                btc.trade_for_probability(probability, costs)
                if model == "brownian-value"
                else trade_for_signal(probability, costs)
            )
            if trade:
                side, _, cost = trade
                won = row["winner_up"] if side == "up" else not row["winner_up"]
                pnl = btc.realized_net(row["winner_up"], side, cost)
                trades.append({"start": row["entry_timestamp"], "won": won, "pnl": pnl})
        metrics.update({
            "trades": len(trades),
            "trade_win_rate": statistics.mean(row["won"] for row in trades)
            if trades else None,
            "mean_net_per_dollar": statistics.mean(row["pnl"] for row in trades)
            if trades else None,
            "total_net_at_one_dollar_per_trade": sum(row["pnl"] for row in trades),
            "day_bootstrap_95pct": day_bootstrap_interval(
                trades, lambda row: row["pnl"]),
        })
        result[model] = metrics
    return result


def outcome_persistence(rows):
    matched = [row for row in rows if row["features"]["lag1_up"] in (0.0, 1.0)]
    if not matched:
        return {"n": 0}
    conditional = {}
    for previous_up in (False, True):
        group = [row for row in matched
                 if bool(row["features"]["lag1_up"]) == previous_up]
        conditional[str(previous_up).lower()] = {
            "n": len(group),
            "next_up_rate": statistics.mean(row["winner_up"] for row in group)
            if group else None,
        }
    return {
        "n": len(matched),
        "lag1_accuracy": statistics.mean(
            bool(row["features"]["lag1_up"]) == row["winner_up"] for row in matched),
        "next_up_rate": statistics.mean(row["winner_up"] for row in matched),
        "conditional_next_up_rate": conditional,
    }


def build_result(observations, as_of, evaluation_days, training_days):
    scored = walk_forward_predictions(
        observations, as_of, evaluation_days, training_days)
    results = {}
    for rule_name, config in ENTRY_RULES.items():
        rows = [row for row in scored if row["rule"] == rule_name]
        eligible = [row for row in rows
                    if row["up_quote"] is not None and row["down_quote"] is not None]
        results[rule_name] = {
            "duration_seconds": config["duration"],
            "entry_seconds_after_market_start": config["offset"],
            "minutes_to_close": (config["duration"] - config["offset"]) / 60,
            "evaluation_days": sorted({row["day"] for row in rows}),
            "forecast_rows": len(rows),
            "paired_quote_rows": len(eligible),
            "mean_quote_age_seconds": (
                statistics.mean(
                    max(row["quote_age"]["up"], row["quote_age"]["down"])
                    for row in eligible)
                if eligible else None
            ),
            "spot_side_accuracy": (
                statistics.mean(
                    row["above_target"] == row["winner_up"] for row in rows
                    if row["above_target"] is not None)
                if rows else None
            ),
            "market_implied_accuracy": (
                statistics.mean(
                    (row["market_probability"] >= 0.5) == row["winner_up"]
                    for row in eligible)
                if eligible else None
            ),
            "outcome_persistence": outcome_persistence(rows),
            "by_slippage": {
                f"{cents}c": score_predictions(eligible, cents)
                for cents in SLIPPAGE_CENTS
            },
            "training_rows_min": min((row["training_rows"] for row in rows), default=0),
            "training_rows_max": max((row["training_rows"] for row in rows), default=0),
        }
    return {
        "as_of_utc": as_of.isoformat(),
        "evaluation_days": evaluation_days,
        "training_lookback_days": training_days,
        "features": list(FEATURE_NAMES),
        "models": {
            "spot-side": "Choose Up when Coinbase BTC spot is above the published Chainlink target at entry; otherwise Down.",
            "brownian": "Zero-drift Brownian probability using preceding 60 one-minute Coinbase returns.",
            "brownian-value": "Same Brownian forecast, but buy whichever side has the higher estimated after-cost value; this can oppose the forecast's majority direction.",
            "lag-markov": "Smoothed transition probability from the prior 28 days of same-horizon Up/Down market outcomes.",
            "logistic": "Standardized L2 logistic regression, retrained once per UTC test day on the preceding 28 days.",
            "shallow-tree": "Depth-2 decision tree with at least 40 training examples per leaf, retrained daily.",
            "market": "Entry-time historical Up/Down last-price ratio; calibration baseline, not a directional trading rule.",
        },
        "horizons": results,
        "limitations": [
            "Historical Polymarket last prices are not archived asks or depth; 1c and 3c buffers are cost stresses, not verified fills.",
            "Coinbase spot is a proxy for the official Chainlink TWAP target and settlement stream.",
            "The 1h market family only has about five weeks of resolved coverage; 28-day training leaves a short holdout.",
            "One-minute outcome-price history is limited to the recent week, so the 15m two-minute-entry evaluation is short.",
            "Seven evaluation days are too few for reliable confidence intervals, platform rankings, or production-readiness claims.",
            "Neural networks and language models are not used: this data is small, tabular, and time-dependent; greater model complexity would increase overfit risk rather than establish an edge.",
            "No external platform account, API key, browser storage, or real-money order was accessed.",
        ],
    }


def render_report(result):
    lines = [
        "# BTC late-entry rule paper study",
        "",
        f"Frozen cutoff: {result['as_of_utc']}. Historical simulation only; no orders.",
        "",
        "## Strategy definitions and evaluation",
        "",
        "- **1h / 5m to close:** at minute 55, choose Up if Coinbase BTC-USD is above the published market target; otherwise Down.",
        "- **15m / 2m to close:** at minute 13, apply the same spot-versus-target rule.",
        f"- Models are evaluated on a rolling-origin holdout covering {result['evaluation_days']} days. Each daily fit sees only same-horizon markets settled in the preceding {result['training_lookback_days']} days; model settings are fixed rather than selected against the holdout.",
        "- The supervised comparisons are L2 logistic regression and a depth-2 decision tree. Baselines include spot-side, Brownian-direction, Brownian-value selection, lagged-outcome Markov, and market-implied probability.",
        "- Day-cluster bootstrap intervals are reported only with at least 10 distinct test dates; this short test window does not meet that threshold.",
        "",
        "Accuracy is the share of directional forecasts that match final market settlement. Direction-following rows buy only the forecast side when its probability exceeds estimated all-in cost. `brownian-value` instead selects the side with the largest expected-value margin and can bet against the Brownian majority direction. P&L is normalized per $1 of entry cost.",
        "",
    ]
    for name, result_key in (
        ("1-hour market, enter 5 minutes before close", "1h_last5m"),
        ("15-minute market, enter 2 minutes before close", "15m_last2m"),
    ):
        horizon = result["horizons"][result_key]
        persistence = horizon["outcome_persistence"]
        down = persistence.get("conditional_next_up_rate", {}).get("false", {})
        up = persistence.get("conditional_next_up_rate", {}).get("true", {})
        lines.extend([
            f"## {name}",
            "",
            f"- OOS dates: {', '.join(horizon['evaluation_days']) or 'none'}; forecast rows: {horizon['forecast_rows']}; both outcome quotes available: {horizon['paired_quote_rows']}; mean quote age: {format_number(horizon['mean_quote_age_seconds'])}s.",
            f"- Minimum daily training sample: {horizon['training_rows_min']} markets. Spot-side hit rate: {format_number(horizon['spot_side_accuracy'])}; market-implied direction hit rate on paired-quote rows: {format_number(horizon['market_implied_accuracy'])}.",
            f"- Prior-market outcomes: lag-1 hit rate {format_number(persistence.get('lag1_accuracy'))} across {persistence.get('n', 0)} markets; next-Up rate was {format_percent(down.get('next_up_rate'))} after prior Down (n={down.get('n', 0)}) and {format_percent(up.get('next_up_rate'))} after prior Up (n={up.get('n', 0)}).",
            "",
            "|Model|Forecast accuracy|Brier|Trades (1¢)|Win rate|Mean net / $1 (1¢)|Total net¹|Trades (3¢)|Mean net / $1 (3¢)|Total net¹|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for model in ("spot-side", "brownian", "brownian-value", "lag-markov",
                      "logistic", "shallow-tree", "market"):
            one = horizon["by_slippage"]["1c"].get(model, {})
            three = horizon["by_slippage"]["3c"].get(model, {})
            lines.append(
                f"|{model}|{format_number(one.get('accuracy'))}|"
                f"{format_number(one.get('brier'))}|{one.get('trades', 0)}|"
                f"{format_number(one.get('trade_win_rate'))}|"
                f"{format_number(one.get('mean_net_per_dollar'))}|"
                f"{format_number(one.get('total_net_at_one_dollar_per_trade'))}|"
                f"{three.get('trades', 0)}|"
                f"{format_number(three.get('mean_net_per_dollar'))}|"
                f"{format_number(three.get('total_net_at_one_dollar_per_trade'))}|"
            )
        lines.extend(["", "¹ Total assumes a flat $1 stake on every qualifying trade; no compounding.", ""])
    best_one = _best_strategy(result, "1c")
    best_three = _best_strategy(result, "3c")
    best_text = "No strategy produced at least 20 trades."
    if best_one:
        best_text = (
            f"Best observed in this local replay was {best_one['rule']} / {best_one['model']}: "
            f"{format_percent(best_one['mean_net_per_dollar'])} net per $1 staked over "
            f"{best_one['trades']} trades at 1¢ slippage."
        )
        if best_three and best_three["rule"] == best_one["rule"] \
                and best_three["model"] == best_one["model"]:
            best_text += (
                f" It remained positive at 3¢ ({format_percent(best_three['mean_net_per_dollar'])} "
                f"over {best_three['trades']} trades)."
            )
    lines.extend([
        "## Interpretation",
        "",
        best_text,
        "",
        f"That short-horizon result is not proof of an edge: it covers only eight partial UTC dates, so no day-cluster confidence interval is reported. The previous full 90-day exploration's post-hoc-selected 1h Brownian value-selection cell showed +7.99% per $1 at 1¢ (468 trades), but its day-bootstrap 95% interval was [-16.98%, +39.19%] and its 3¢ stress was -7.17% (326 trades). The current 1h Brownian value-selection row returned {format_percent(result['horizons']['1h_last5m']['by_slippage']['1c']['brownian-value']['mean_net_per_dollar'])} at 1¢ over {result['horizons']['1h_last5m']['by_slippage']['1c']['brownian-value']['trades']} trades; the direct spot-side rule returned {format_percent(result['horizons']['1h_last5m']['by_slippage']['1c']['spot-side']['mean_net_per_dollar'])}. This evidence does not justify calling the strategy production-ready.",
        "",
    ])
    lines.extend([
        "## Named paper-trading platforms",
        "",
        "|Platform|What public documentation says|Why no platform-specific result is reported|",
        "|---|---|---|",
        "|PredictMirror|Browser/local-storage simulator; live book and slippage; no sign-up.|Live-only, no historical replay/API to run the past entry timestamps.|",
        "|PolyTrackers|Mock trading requires a user-issued Agent API key with `mock:trade`; a documented sports-gap REST route is strategy-specific.|No key supplied; no authenticated trade or account access. Cannot claim an executed BTC experiment.|",
        "|PolySimulator|Paper orders simulate against live odds; API trade key required; supports BTC Up/Down 1H and 15M when active.|No key supplied and historical endpoint is not a replay of archived order books.|",
        "|Polysandbox|Paper FAK/GTC orders use live CLOB bid/ask; API key required.|No key supplied; live fills cannot reproduce historical entries.|",
        "|PaperMarket|Public repository says backend is currently down; market sync is every 10 minutes.|Unavailable per its README and too slow to validate 2m/5m cutoffs.|",
        "",
        "The table is a capability check, not a platform benchmark. A fair cross-platform comparison would need identical timestamps, market IDs, account state, fees, and comparable order-book fills. This historical archive lacks executable historical books, and no credentials were provided or accessed.",
        "",
        "## Limitations",
        "",
    ])
    lines.extend(f"- {item}" for item in result["limitations"])
    lines.extend([
        "",
        "## Reproducibility",
        "",
        "From `btc/`, run `py entry_rule_study.py --as-of 2026-12-22T15:15:00Z --days 90 --fast-days 7` and `py -m unittest -v test_entry_rule_study.py`. Public market/candle responses use the existing ignored research cache.",
        "",
        "Sources: [PolySimulator developer docs](https://docs.polysimulator.com/quickstart), [PolySimulator Up/Down markets](https://docs.polysimulator.com/market-data/updown-markets), [Polysandbox docs](https://docs.polysandbox.trade/getting-started/overview.md), [PolyTrackers API docs](https://polytrackers.com/docs/api), [PredictMirror](https://predictmirror.com/), [PaperMarket repository](https://github.com/natedemoss/papermarket).",
        "",
    ])
    return "\n".join(lines)


def format_number(value):
    return "—" if value is None else f"{value:.3f}"


def format_percent(value):
    return "—" if value is None else f"{value:.2%}"


def _best_strategy(result, slippage):
    candidates = []
    for rule_name, horizon in result["horizons"].items():
        for model, metrics in horizon["by_slippage"][slippage].items():
            if metrics.get("trades", 0) >= 20 and metrics.get("mean_net_per_dollar") is not None:
                candidates.append({
                    "rule": rule_name,
                    "model": model,
                    "trades": metrics["trades"],
                    "mean_net_per_dollar": metrics["mean_net_per_dollar"],
                })
    return max(candidates, key=lambda row: row["mean_net_per_dollar"], default=None)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", help="freeze data cutoff in UTC, ISO 8601")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--fast-days", type=int, default=7)
    parser.add_argument("--evaluation-days", type=int, default=EVALUATION_DAYS)
    parser.add_argument("--training-days", type=int, default=TRAIN_DAYS)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    if not 1 <= args.days <= btc.MAX_SAMPLE_DAYS:
        parser.error(f"--days must be between 1 and {btc.MAX_SAMPLE_DAYS}")
    if not 1 <= args.fast_days <= args.days:
        parser.error("--fast-days must be between 1 and --days")
    if not 1 <= args.evaluation_days <= 30:
        parser.error("--evaluation-days must be between 1 and 30")
    if not 1 <= args.training_days < args.days:
        parser.error("--training-days must be positive and less than --days")
    if not 1 <= args.workers <= 20:
        parser.error("--workers must be between 1 and 20")
    return args


def main(argv=None):
    args = parse_args(argv)
    as_of = parse_datetime(args.as_of) if args.as_of else dt.datetime.now(dt.timezone.utc)
    markets, candles, coverage = btc.acquire(
        days=args.days, fast_days=args.fast_days, workers=args.workers,
        end_timestamp=int(as_of.timestamp()))
    observations = build_observations(markets, candles, as_of, args.training_days)
    result = build_result(observations, as_of, args.evaluation_days, args.training_days)
    result["data_coverage"] = coverage
    OUTPUT_JSON.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                           encoding="utf-8")
    OUTPUT_REPORT.write_text(render_report(result), encoding="utf-8")
    print(f"Saved {OUTPUT_REPORT.name} and {OUTPUT_JSON.name}")
    for name, horizon in result["horizons"].items():
        print(name, json.dumps({
            "dates": horizon["evaluation_days"],
            "forecast_rows": horizon["forecast_rows"],
            "paired_quote_rows": horizon["paired_quote_rows"],
            "spot_side_accuracy": horizon["spot_side_accuracy"],
            "1c": horizon["by_slippage"]["1c"],
            "3c": horizon["by_slippage"]["3c"],
        }, indent=2))


if __name__ == "__main__":
    main()
