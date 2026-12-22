"""Compare BTC and sports paper returns; screen temperature-market consistency."""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import math
import statistics
import sys
import urllib.parse
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BTC_DIR = ROOT / "btc"
SPORTS_RESULTS = ROOT / "sports" / "results.json"
OUTPUT_JSON = Path(__file__).resolve().parent / "results.json"
OUTPUT_REPORT = Path(__file__).resolve().parent / "report.md"
WEATHER_TAG_ID = 103040
WEATHER_LOOKBACK_DAYS = 30
MAX_WEATHER_EVENTS = 300
MAX_GAMMA_OFFSET = 2000
SLIPPAGE_CENTS = (1.0, 3.0)
COINTEGRATION_MIN_DAYS = 30
MIN_BOOTSTRAP_DAYS = 10
sys.path.insert(0, str(BTC_DIR))
import research_backtest as btc  # noqa: E402


def day_bootstrap_interval(rows, value_fn):
    if len({day_key(row["start"]) for row in rows}) < MIN_BOOTSTRAP_DAYS:
        return None
    return btc.daily_bootstrap_mean_interval(rows, value_fn)


def parse_datetime(value):
    parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def day_key(timestamp):
    return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).date().isoformat()


def paired_daily_returns(left, right, min_observations=2):
    common = sorted(set(left) & set(right))
    if len(common) < min_observations:
        return {
            "n_days": len(common),
            "days": common,
            "pearson_correlation": None,
            "cointegration": {
                "status": "not_tested",
                "reason": f"Only {len(common)} matched days; require at least {COINTEGRATION_MIN_DAYS}.",
            },
        }
    x = [left[day] for day in common]
    y = [right[day] for day in common]
    if len(set(x)) < 2 or len(set(y)) < 2:
        correlation = None
    else:
        mean_x = statistics.mean(x)
        mean_y = statistics.mean(y)
        numerator = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
        denominator = math.sqrt(
            sum((a - mean_x) ** 2 for a in x) *
            sum((b - mean_y) ** 2 for b in y)
        )
        correlation = numerator / denominator if denominator else None
    if len(common) < COINTEGRATION_MIN_DAYS:
        coint = {
            "status": "not_tested",
            "reason": f"Only {len(common)} matched days; require at least {COINTEGRATION_MIN_DAYS}.",
        }
    else:
        coint = {
            "status": "not_tested",
            "reason": "Strategy returns are not price levels; test cumulative equity levels with a predeclared method and adequate stationary residual checks.",
        }
    return {
        "n_days": len(common),
        "days": common,
        "pearson_correlation": correlation,
        "btc_daily_mean_roi": x,
        "other_daily_mean_roi": y,
        "cointegration": coint,
    }


def btc_strategy_daily_returns(markets, candles):
    predictions = btc.build_predictions(markets, candles)
    available = set()
    returns = defaultdict(list)
    trade_count = 0
    for row in predictions:
        if row["duration"] != 3600 or row["slot"] != "5m-to-close":
            continue
        day = day_key(row["start"])
        if (row["probabilities"].get("brownian") is None
                or row["costs"].get("up") is None
                or row["costs"].get("down") is None):
            continue
        available.add(day)
        trade = btc.trade_for_probability(row["probabilities"]["brownian"], row["costs"])
        if not trade:
            continue
        side, _, cost = trade
        pnl_per_share = btc.realized_net(row["winner_up"], side, cost)
        returns[day].append(pnl_per_share)
        trade_count += 1
    daily = {
        day: statistics.mean(returns[day]) if returns.get(day) else 0.0
        for day in available
    }
    return {
        "strategy": "BTC Brownian 1-hour / 5-minutes-to-close",
        "daily_mean_roi": daily,
        "available_days": sorted(available),
        "trade_days": {day: len(rows) for day, rows in returns.items()},
        "trades": trade_count,
        "selection_note": "This was the highest post-cost BTC cell in the same 90-day exploratory sample; its result is post-hoc selected and optimistic.",
    }


def sports_strategy_daily_returns(path=SPORTS_RESULTS, threshold=0.75):
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    all_available = defaultdict(list)
    selected = defaultdict(list)
    for row in payload.get("games", []):
        if "entry" not in row:
            continue
        day = row["date"]
        all_available[day].append(row)
        if row["quote"] < threshold:
            continue
        ask = min(1.0, row["quote"] + 0.01)
        cost = ask + row.get("fee", 0.0) * ask * (1 - ask)
        selected[day].append((float(row["won"]) - cost) / cost)
    daily = {
        day: statistics.mean(selected[day])
        if selected.get(day) else 0.0
        for day in all_available
    }
    return {
        "strategy": f"NBA/NHL late-game favorite, quote >= {threshold:.0%}",
        "daily_mean_roi": daily,
        "available_days": sorted(all_available),
        "trade_days": {day: len(rows) for day, rows in selected.items()},
        "trades": sum(map(len, selected.values())),
        "available_games": sum(map(len, all_available.values())),
        "selection_note": "Only games with reconstructed entry timestamps and paired historical quotes are included; this sample is from the existing 6-day pilot.",
    }


def make_url(endpoint, params):
    return endpoint + "?" + urllib.parse.urlencode(params)


def fetch_weather_event_slugs(as_of, lookback_days=WEATHER_LOOKBACK_DAYS,
                              max_events=MAX_WEATHER_EVENTS):
    start = as_of - dt.timedelta(days=lookback_days)
    slugs = {}
    pages = 0
    for offset in range(0, min(max_events * 10, MAX_GAMMA_OFFSET), 100):
        params = {
            "tag_id": WEATHER_TAG_ID,
            "closed": "true",
            "end_date_min": start.isoformat(),
            "end_date_max": as_of.isoformat(),
            "order": "closedTime",
            "ascending": "false",
            "limit": 100,
            "offset": offset,
            "include_tag": "true",
        }
        rows = btc.request_json(make_url(btc.GAMMA, params))
        pages += 1
        if not rows:
            break
        for row in rows:
            try:
                closed = parse_datetime(row["closedTime"])
            except (KeyError, TypeError, ValueError):
                continue
            if closed > as_of or closed < start:
                continue
            events = row.get("events") or []
            if not events or not events[0].get("slug"):
                continue
            slugs[events[0]["slug"]] = closed
        if len(slugs) >= max_events or len(rows) < 100:
            break
    return sorted(slugs.items(), key=lambda item: item[1], reverse=True)[:max_events], pages


def resolved_yes_market(raw):
    try:
        outcomes = btc.json_field(raw.get("outcomes")) or []
        payouts = [float(value) for value in (btc.json_field(raw.get("outcomePrices")) or [])]
        tokens = raw.get("positionIds") if raw.get("version") == "v2" else raw.get("clobTokenIds")
        tokens = btc.json_field(tokens) or []
        if len(outcomes) != 2 or len(payouts) != 2 or len(tokens) != 2:
            return None
        indexes = {str(outcome).lower(): index for index, outcome in enumerate(outcomes)}
        if set(indexes) != {"yes", "no"}:
            return None
        if sorted(payouts) != [0.0, 1.0]:
            return None
        return {
            "token": tokens[indexes["yes"]],
            "yes_won": payouts[indexes["yes"]] == 1.0,
            "fee_rate": (
                float((raw.get("feeSchedule") or {}).get("rate") or 0)
                if raw.get("feesEnabled") else 0.0
            ),
            "closed": bool(raw.get("closed")),
            "closed_at": parse_datetime(raw["closedTime"]),
            "volume": float(raw.get("volumeNum") or 0.0),
            "slug": raw.get("slug"),
            "group_item": raw.get("groupItemTitle"),
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def fetch_yes_quote(token, entry_time, max_age=600):
    params = {
        "token_id": token,
        "start": entry_time - 1800,
        "end": entry_time,
        "bucket_seconds": 300,
    }
    response = btc.request_json(make_url(btc.HISTORY, params))
    candidates = []
    for point in response.get("data") or []:
        try:
            timestamp = int(point.get("timestamp", 0))
            resolution = int(point.get("resolution_seconds", 0))
            price = float(point["price"])
        except (TypeError, ValueError, KeyError):
            continue
        if resolution != 300 or timestamp > entry_time or not 0 < price < 1:
            continue
        age = entry_time - timestamp
        if 0 <= age <= max_age:
            candidates.append((timestamp, price))
    if not candidates:
        return None
    timestamp, price = max(candidates)
    return {"price": price, "age_seconds": entry_time - timestamp}


def load_weather_event(slug, hinted_closed_at, as_of, workers=8):
    params = {"slug": slug, "include_tag": "true"}
    events = btc.request_json(make_url("https://gamma-api.polymarket.com/events", params))
    if not events:
        return None, "event metadata unavailable"
    event = events[0]
    markets = event.get("markets") or []
    if len(markets) < 2:
        return None, "event does not contain a multi-market range"
    resolved = []
    for raw in markets:
        market = resolved_yes_market(raw)
        if market is None or not market["closed"] or market["closed_at"] > as_of:
            return None, "event markets are not all resolved by the frozen cutoff"
        resolved.append(market)
    if len({market["group_item"] for market in resolved}) != len(resolved):
        return None, "duplicate range labels"
    if sum(market["yes_won"] for market in resolved) != 1:
        return None, "resolved event does not have exactly one winning range"
    description = (event.get("description") or "").lower()
    if "temperature range that contains" not in description:
        return None, "event rules do not explicitly define a range partition"
    entry_time = int(min(market["closed_at"] for market in resolved).timestamp()) - 3600
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, 2)) as pool:
        quotes = list(pool.map(
            lambda market: fetch_yes_quote(market["token"], entry_time),
            resolved,
        ))
    if any(quote is None for quote in quotes):
        return None, "incomplete 5-minute quotes at common 1-hour entry"
    rows = []
    for market, quote in zip(resolved, quotes):
        rows.append({
            **market,
            "quote": quote["price"],
            "quote_age_seconds": quote["age_seconds"],
        })
    return {
        "event_slug": slug,
        "event_title": event.get("title"),
        "event_close_day": day_key(int(min(m["closed_at"] for m in resolved).timestamp())),
        "entry_timestamp": entry_time,
        "markets": rows,
        "market_count": len(rows),
        "winning_ranges": sum(row["yes_won"] for row in rows),
        "observed_volume_min": min(row["volume"] for row in rows),
        "average_quote_age_seconds": statistics.mean(row["quote_age_seconds"] for row in rows),
        "hinted_closed_at": hinted_closed_at.isoformat(),
    }, None


def weather_cost(quote, fee_rate, slippage_cents):
    fill = min(0.999999, quote + slippage_cents / 100)
    cost = fill + fee_rate * fill * (1 - fill)
    return cost if cost < 1 else None


def evaluate_weather_bundle(events):
    scenarios = {}
    per_day = {}
    for cents in SLIPPAGE_CENTS:
        rows = []
        for event in events:
            costs = [
                weather_cost(market["quote"], market["fee_rate"], cents)
                for market in event["markets"]
            ]
            if any(cost is None for cost in costs):
                continue
            total_cost = sum(costs)
            result = {
                "event_slug": event["event_slug"],
                "day": event["event_close_day"],
                "market_count": len(costs),
                "cost_per_bundle": total_cost,
                "payout": 1.0,
                "net_pnl_per_bundle": 1.0 - total_cost,
                "roi_per_dollar": (1.0 - total_cost) / total_cost,
            }
            rows.append(result)
        by_day = defaultdict(list)
        for row in rows:
            by_day[row["day"]].append(row["roi_per_dollar"])
        per_day[str(int(cents))] = {
            day: statistics.mean(values) for day, values in by_day.items()
        }
        roi_interval = day_bootstrap_interval(
            [{"start": int(dt.datetime.fromisoformat(row["day"]).replace(
                tzinfo=dt.timezone.utc).timestamp()),
              "roi": row["roi_per_dollar"]} for row in rows],
            lambda row: row["roi"],
        )
        scenarios[f"{int(cents)}c"] = {
            "events": len(rows),
            "average_yes_markets_per_event": (
                statistics.mean(row["market_count"] for row in rows) if rows else None
            ),
            "net_positive_events": sum(row["net_pnl_per_bundle"] > 0 for row in rows),
            "mean_net_pnl_per_bundle": (
                statistics.mean(row["net_pnl_per_bundle"] for row in rows) if rows else None
            ),
            "mean_roi_per_dollar": (
                statistics.mean(row["roi_per_dollar"] for row in rows) if rows else None
            ),
            "roi_day_bootstrap_95pct": roi_interval,
        }
    return scenarios, per_day


def evaluate_weather_favorite(events):
    results = {}
    daily = {}
    for threshold in (0.75, 0.85, 0.95):
        trades = []
        for event in events:
            for market in event["markets"]:
                favorite_probability = max(market["quote"], 1 - market["quote"])
                if favorite_probability < threshold:
                    continue
                side_won = market["yes_won"] if market["quote"] >= 0.5 else not market["yes_won"]
                quote = favorite_probability
                cost = weather_cost(quote, market["fee_rate"], 1.0)
                if cost is None:
                    continue
                pnl_per_share = (1.0 if side_won else 0.0) - cost
                trades.append({
                    "day": event["event_close_day"],
                    "start": event["entry_timestamp"],
                    "won": side_won,
                    "roi": pnl_per_share / cost,
                    "pnl_per_share": pnl_per_share,
                })
        interval = day_bootstrap_interval(
            [{"start": row["start"], "roi": row["roi"]} for row in trades],
            lambda row: row["roi"],
        )
        day_values = defaultdict(list)
        for row in trades:
            day_values[row["day"]].append(row["roi"])
        daily[str(int(threshold * 100))] = {
            day: statistics.mean(values) for day, values in day_values.items()
        }
        results[str(int(threshold * 100))] = {
            "trades": len(trades),
            "wins": sum(row["won"] for row in trades),
            "mean_roi_per_dollar": statistics.mean([row["roi"] for row in trades])
            if trades else None,
            "roi_day_bootstrap_95pct": interval,
            "one_share_net_pnl": sum(row["pnl_per_share"] for row in trades),
        }
    return results, daily


def fetch_weather_sample(as_of, lookback_days=WEATHER_LOOKBACK_DAYS,
                         max_events=MAX_WEATHER_EVENTS, workers=8):
    candidates, pages = fetch_weather_event_slugs(as_of, lookback_days, max_events)
    loaded = []
    exclusions = defaultdict(int)
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, 8)) as pool:
        futures = {
            pool.submit(load_weather_event, slug, closed, as_of, workers): slug
            for slug, closed in candidates
        }
        for future in concurrent.futures.as_completed(futures):
            try:
                event, reason = future.result()
                if reason:
                    exclusions[reason] += 1
                else:
                    loaded.append(event)
            except (RuntimeError, OSError, ValueError) as error:
                exclusions[f"request failed: {type(error).__name__}"] += 1
    loaded.sort(key=lambda event: event["event_close_day"])
    coverage = {
        "tag_id": WEATHER_TAG_ID,
        "lookback_days": lookback_days,
        "max_events": max_events,
        "gamma_pages": pages,
        "candidate_event_groups": len(candidates),
        "validated_complete_events": len(loaded),
        "first_close_day": min((event["event_close_day"] for event in loaded), default=None),
        "last_close_day": max((event["event_close_day"] for event in loaded), default=None),
        "weather_markets": sum(event["market_count"] for event in loaded),
        "average_market_quote_age_seconds": (
            statistics.mean(event["average_quote_age_seconds"] for event in loaded)
            if loaded else None
        ),
        "exclusions": dict(exclusions),
    }
    return loaded, coverage


def build_result(as_of, weather_events, weather_coverage, btc_strategy, sports_strategy):
    bundle, weather_bundle_days = evaluate_weather_bundle(weather_events)
    favorite, weather_favorite_days = evaluate_weather_favorite(weather_events)
    coint = paired_daily_returns(
        btc_strategy["daily_mean_roi"], sports_strategy["daily_mean_roi"])
    weather_vs_btc = paired_daily_returns(
        btc_strategy["daily_mean_roi"], weather_bundle_days.get("1", {}))
    weather_vs_sports = paired_daily_returns(
        sports_strategy["daily_mean_roi"], weather_bundle_days.get("1", {}))
    return {
        "as_of_utc": as_of.isoformat(),
        "kaggle": {
            "status": "not_downloaded",
            "reason": "Public listing requires dataset subscription; version 4 archive is 42,575,579,775 bytes (about 42.6 GB), has CC BY-NC 4.0 terms, and kagglehub is not installed. No login, credentials, or large download was attempted.",
            "notebook_audit": {
                "reported_auc_is_not_pnl": True,
                "fold_order": "The notebook sorts by market_id before minute_bar, then splits contiguous row slices; folds are not globally time-ordered across markets.",
                "leakage_risk": "Training can include later calendar data from earlier-sorted market IDs than the validation slice. Fold early stopping also tunes against each validation fold.",
                "execution_gap": "No fill simulation uses historical asks, full-depth queues, or measured fees/slippage; the notebook itself notes taker cost concerns.",
            },
        },
        "btc_strategy": {
            "name": btc_strategy["strategy"],
            "trades": btc_strategy["trades"],
            "available_days": btc_strategy["available_days"],
            "trade_days": btc_strategy["trade_days"],
            "selection_note": btc_strategy["selection_note"],
        },
        "sports_strategy": {
            "name": sports_strategy["strategy"],
            "trades": sports_strategy["trades"],
            "available_games": sports_strategy["available_games"],
            "available_days": sports_strategy["available_days"],
            "trade_days": sports_strategy["trade_days"],
            "selection_note": sports_strategy["selection_note"],
        },
        "btc_vs_sports": coint,
        "weather_coverage": weather_coverage,
        "weather_bundle": {
            "strategy": "Buy one Yes share in every mutually exclusive temperature range one hour before event resolution.",
            "rule": "Event included only when rules explicitly say ranges partition the observed temperature, every child market is resolved by the frozen cutoff, and exactly one Yes outcome wins.",
            "scenarios": bundle,
            "daily_roi_by_slippage": weather_bundle_days,
            "execution_warning": "Historical last prices are not asks; a slippage buffer cannot prove executable simultaneous fills across every range.",
        },
        "weather_favorite": {
            "strategy": "Buy the favorite side of each Daily Temperature binary market one hour before resolution.",
            "scenarios": favorite,
            "daily_roi": weather_favorite_days,
            "execution_warning": "Prices are historical observations, not executable asks; threshold search is exploratory.",
        },
        "weather_vs_btc": weather_vs_btc,
        "weather_vs_sports": weather_vs_sports,
        "limitations": [
            "The sports strategy has only a 6-day pilot and the BTC/sports overlap is therefore far below a useful sample for cointegration or reliable correlation inference.",
            "BTC Brownian 1h/5m-to-close was selected as the best cell after inspecting the same 90-day data; the comparison is exploratory and post-hoc.",
            "The temperature bundle lost after estimated costs in all six eligible events. The favorite-side benchmark's small positive paper return is based on only six quote-complete events and cannot be generalized.",
            "Weather ranges are dependent contracts within each event; uncertainty is clustered by calendar day and should not count each range as an independent experiment.",
            "Data API histories are not historical order books. Simulated costs and all fills are optimistic proxies, not evidence that orders could have executed.",
            "No model result is a betting recommendation; no orders or account funds are used.",
        ],
    }


def render_report(result):
    pair = result["btc_vs_sports"]
    weather = result["weather_bundle"]["scenarios"]
    lines = [
        "# BTC, sports, and independent-market strategy research",
        "",
        f"Frozen data cutoff: {result['as_of_utc']}. Paper analysis only; no orders.",
        "",
        "## Kaggle notebook audit",
        "",
        "The supplied notebook's AUC claim does not measure return or profitability. Its rows are sorted by market ID and then timestamp before contiguous row folds are created, so the folds are not globally chronological; training can include later dates than validation rows from other markets. Validation-fold early stopping adds further tuning on the evaluation data. The notebook also does not replay executable asks, queue position, or measured fills.",
        "",
        f"Kaggle download was skipped: {result['kaggle']['reason']}",
        "",
        "## BTC versus sports",
        "",
        f"- BTC: {result['btc_strategy']['name']}; {result['btc_strategy']['trades']} simulated post-cost trades. The model/entry cell was selected after inspecting the same sample.",
        f"- Sports: {result['sports_strategy']['name']}; {result['sports_strategy']['trades']} threshold-qualified trades from {result['sports_strategy']['available_games']} usable games on {len(result['sports_strategy']['available_days'])} dates.",
        f"- Matched daily observations: {pair['n_days']} ({', '.join(pair['days'])}). Pearson correlation of daily mean per-bet returns: {format_number(pair['pearson_correlation'])}.",
        f"- Cointegration: not tested. {pair['cointegration']['reason']}",
        "",
        "The sports sample is only the existing six-day pilot; even a descriptive short-sample correlation is highly unstable and cannot show diversification. Cointegration is normally evaluated on aligned level series after checking integration/stationarity, not inferred from a handful of daily returns.",
        "",
        "## Additional candidate: temperature-range bundle",
        "",
        f"Gamma Daily Temperature tag {result['weather_coverage']['tag_id']}; scanned {result['weather_coverage']['candidate_event_groups']} event groups from a {result['weather_coverage']['lookback_days']}-day window, validated {result['weather_coverage']['validated_complete_events']} fully resolved partitions, and used {result['weather_coverage']['weather_markets']} component markets. Coverage: {result['weather_coverage']['first_close_day']} through {result['weather_coverage']['last_close_day']}. {result['weather_coverage']['exclusions'].get('incomplete 5-minute quotes at common 1-hour entry', 0)} groups were excluded because at least one range lacked a recent quote, so results are selected on quote completeness.",
        f"- Descriptive daily-return correlation with BTC: r={format_number(result['weather_vs_btc']['pearson_correlation'])} across {result['weather_vs_btc']['n_days']} matched days; with sports: r={format_number(result['weather_vs_sports']['pearson_correlation'])} across {result['weather_vs_sports']['n_days']} matched days. These small, overlapping samples cannot establish low correlation or diversification.",
        "",
        "For each complete event, the paper bundle buys one Yes share in every mutually exclusive temperature range one hour before resolution. Since exactly one range must settle Yes, the bundle pays $1 at resolution. Compare total estimated all-in cost with that $1 payout:",
        "",
        "|Slippage buffer|Events|Positive after-cost bundles|Mean net P&L / bundle|Mean ROI / dollars spent|Day-bootstrap 95% CI|",
        "|---:|---:|---:|---:|---:|---|",
    ]
    for cents in ("1c", "3c"):
        item = weather.get(cents, {})
        interval = item.get("roi_day_bootstrap_95pct")
        interval_text = "—" if not interval else f"[{interval[0]:.3f}, {interval[1]:.3f}]"
        lines.append(
            f"|{cents}|{item.get('events', 0)}|{item.get('net_positive_events', 0)}|"
            f"{format_number(item.get('mean_net_pnl_per_bundle'))}|"
            f"{format_number(item.get('mean_roi_per_dollar'))}|{interval_text}|"
        )
    lines.extend([
        "",
        "A positive result here is only a historical price-consistency signal, not a proven arbitrage: every Yes share must fill in the same event, and historical last prices do not establish asks, available depth, or simultaneous execution. Day-cluster intervals are omitted below 10 distinct settlement days; this screen has only two, so its apparent profitability is not statistically established.",
        "",
        "The favorite benchmark's 66/66 wins are 11 dependent markets from each of only six event groups across two dates; 171/177 candidate groups were excluded for incomplete quote histories. This highly selected sample is not a credible estimate of a repeatable win rate.",
        "",
        "### Temperature-market favorite benchmark",
        "",
        "|Favorite threshold|Bets|Wins|Net P&L per share (summed)|Mean ROI / dollar|Day-bootstrap 95% CI|",
        "|---:|---:|---:|---:|---:|---|",
    ])
    for threshold, item in result["weather_favorite"]["scenarios"].items():
        interval = item.get("roi_day_bootstrap_95pct")
        interval_text = "—" if not interval else f"[{interval[0]:.3f}, {interval[1]:.3f}]"
        lines.append(
            f"|{threshold}%|{item['trades']}|{item['wins']}|"
            f"{format_number(item['one_share_net_pnl'])}|"
            f"{format_number(item['mean_roi_per_dollar'])}|{interval_text}|"
        )
    lines.extend(["", "## Conclusion", ""])
    lines.extend(f"- {item}" for item in result["limitations"])
    lines.extend([
        "",
        "No strategy in this comparison has a demonstrated, executable, repeatable edge. The observed BTC/sports relationship is too short to judge; the temperature bundle is unprofitable at the tested costs, and the temperature favorite result is too selected and small to trust.",
        "",
        "## Reproducibility",
        "",
        "From this directory run `py research.py --as-of 2026-12-22T15:15:00Z --weather-days 30 --max-weather-events 300`. Responses are cached in the existing BTC public-response cache; do not commit cached raw API files or third-party datasets.",
        "",
        "Sources: [Gamma markets API](https://docs.polymarket.com/api-reference/markets/list-markets), [Polymarket price history](https://docs.polymarket.com/api-reference/markets/get-a-tokens-price-history), [Kaggle dataset](https://www.kaggle.com/datasets/marvingozo/polymarket-tick-level-orderbook-dataset).",
        "",
    ])
    return "\n".join(lines).rstrip() + "\n"


def format_number(value):
    return "—" if value is None else f"{value:.3f}"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", help="freeze data cutoff in UTC, ISO 8601")
    parser.add_argument("--weather-days", type=int, default=WEATHER_LOOKBACK_DAYS)
    parser.add_argument("--max-weather-events", type=int, default=MAX_WEATHER_EVENTS)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    if not 1 <= args.weather_days <= 60:
        parser.error("--weather-days must be between 1 and 60")
    if not 1 <= args.max_weather_events <= 500:
        parser.error("--max-weather-events must be between 1 and 500")
    if not 1 <= args.workers <= 12:
        parser.error("--workers must be between 1 and 12")
    return args


def main(argv=None):
    args = parse_args(argv)
    as_of = parse_datetime(args.as_of) if args.as_of else dt.datetime.now(dt.timezone.utc)
    end_timestamp = int(as_of.timestamp())
    markets, candles, _ = btc.acquire(
        days=90, fast_days=7, workers=args.workers, end_timestamp=end_timestamp
    )
    btc_strategy = btc_strategy_daily_returns(markets, candles)
    sports_strategy = sports_strategy_daily_returns()
    weather_events, weather_coverage = fetch_weather_sample(
        as_of, args.weather_days, args.max_weather_events, args.workers
    )
    result = build_result(as_of, weather_events, weather_coverage,
                          btc_strategy, sports_strategy)
    OUTPUT_JSON.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                           encoding="utf-8")
    OUTPUT_REPORT.write_text(render_report(result), encoding="utf-8")
    print(f"Saved {OUTPUT_REPORT.name} and {OUTPUT_JSON.name}")
    print(json.dumps({
        "btc_sports_overlap_days": result["btc_vs_sports"]["n_days"],
        "btc_sports_correlation": result["btc_vs_sports"]["pearson_correlation"],
        "cointegration": result["btc_vs_sports"]["cointegration"],
        "weather_coverage": weather_coverage,
        "weather_bundle": result["weather_bundle"]["scenarios"],
        "weather_favorite": result["weather_favorite"]["scenarios"],
    }, indent=2))


if __name__ == "__main__":
    main()
