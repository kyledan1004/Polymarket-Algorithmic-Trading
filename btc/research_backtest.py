"""Walk-forward paper study of Polymarket BTC Up/Down markets.

Uses public Gamma, Data API v2, Binance, and Coinbase endpoints. It never
places orders and never reads local credentials.
"""
from __future__ import annotations

import argparse
import bisect
import concurrent.futures
import datetime as dt
import hashlib
import json
import math
import random
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache" / "crypto-research"
RESULTS_PATH = ROOT / "research_results.json"
REPORT_PATH = ROOT / "research_report.md"
GAMMA = "https://gamma-api.polymarket.com/markets"
HISTORY = "https://data-api.polymarket.com/v2/prices-history"
BINANCE = "https://api.binance.com/api/v3/klines"
INTERVALS = {"15m": 900, "1h": 3600}
BUCKET = 300
FAST_BUCKET = 60
TRAIN_DAYS = 28
MAX_SAMPLE_DAYS = 90
SLOTS = {
    900: [("5m-after-open", 300, 300), ("5m-to-close", 600, 300),
          ("1m-to-close", 840, 60)],
    3600: [("5m-after-open", 300, 300), ("midpoint", 1800, 300),
           ("5m-to-close", 3300, 300), ("1m-to-close", 3540, 60)],
}
MODELS = ("market", "brownian", "markov", "time-of-week", "btc-state")
KELLY_BANKROLL = 1000.0
FEE_BUFFER_CENTS = 0.01
MARKOV_STATES = 12


def json_field(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def request_json(url, attempts=5):
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".json")
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cache_path.unlink()
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "PolymarketBTCResearch/1.0",
                              "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=25) as response:
                body = response.read()
            value = json.loads(body)
            temporary = cache_path.with_suffix(f".{time.time_ns()}.tmp")
            temporary.write_bytes(body)
            temporary.replace(cache_path)
            return value
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt + 1 == attempts:
                raise RuntimeError(f"HTTP {error.code} from {urllib.parse.urlsplit(url).netloc}") from error
        except (OSError, json.JSONDecodeError) as error:
            if attempt + 1 == attempts:
                raise RuntimeError(f"{type(error).__name__} from {urllib.parse.urlsplit(url).netloc}") from error
        time.sleep(min(2 ** attempt, 12) + random.random() * 0.25)
    raise RuntimeError("Request retries exhausted")


def chunks(values, size):
    for offset in range(0, len(values), size):
        yield values[offset:offset + size]


def market_slugs(start, end, step, label):
    return [f"btc-updown-{label}-{timestamp}" for timestamp in range(start, end, step)]


def fetch_market_metadata(slugs):
    result = {}
    errors = []
    for group in chunks(slugs, 100):
        params = [("slug", slug) for slug in group]
        params.extend((("closed", "true"), ("limit", str(len(group)))))
        url = GAMMA + "?" + urllib.parse.urlencode(params)
        try:
            rows = request_json(url)
            result.update((row.get("slug"), row) for row in rows if row.get("slug"))
        except RuntimeError as error:
            errors.append(str(error))
    return result, errors


def market_resolution(raw, duration):
    slug = raw.get("slug", "")
    try:
        start = int(slug.rsplit("-", 1)[1])
        end = start + duration
        settled_text = str(raw["closedTime"]).replace("Z", "+00:00")
        settled_at = dt.datetime.fromisoformat(settled_text)
        if settled_at.tzinfo is None:
            settled_at = settled_at.replace(tzinfo=dt.timezone.utc)
        outcomes = json_field(raw.get("outcomes")) or []
        prices = [float(value) for value in (json_field(raw.get("outcomePrices")) or [])]
        if len(outcomes) != 2 or len(prices) != 2:
            raise ValueError("not a resolved binary market")
        winners = [outcomes[i] for i, price in enumerate(prices) if price >= 0.999]
        losers = [price for price in prices if price <= 0.001]
        if len(winners) != 1 or len(losers) != 1:
            raise ValueError("settlement is not a single resolved outcome")
        winner = winners[0].lower()
        if winner not in ("up", "down"):
            raise ValueError("unexpected resolved outcome")
        events = raw.get("events") or []
        event = next((item for item in events if item.get("slug") == slug), events[0] if events else {})
        metadata = event.get("eventMetadata") or {}
        target = float(metadata["priceToBeat"])
        final_price = float(metadata["finalPrice"])
        description = (raw.get("description") or "").lower()
        resolution_source = raw.get("resolutionSource") or ""
        if "chainlink" not in description or "twap" not in description:
            raise ValueError("market rules do not identify a Chainlink TWAP")
        if "data.chain.link" not in resolution_source:
            raise ValueError("unexpected settlement source")
        expected = "up" if final_price >= target else "down"
        if expected != winner:
            raise ValueError("published final price disagrees with settled winner")
        token_ids = raw.get("positionIds") if raw.get("version") == "v2" else raw.get("clobTokenIds")
        token_ids = json_field(token_ids) or []
        if len(token_ids) != 2:
            raise ValueError("missing outcome token identifiers")
        outcome_index = {str(value).lower(): index for index, value in enumerate(outcomes)}
        if "up" not in outcome_index or "down" not in outcome_index:
            raise ValueError("missing Up/Down outcomes")
        fee_schedule = raw.get("feeSchedule") or {}
        fee_rate = float(fee_schedule.get("rate") or 0) if raw.get("feesEnabled") else 0.0
        return {
            "slug": slug,
            "start": start,
            "end": end,
            "settled_at": int(settled_at.timestamp()),
            "winner": winner,
            "up_token": token_ids[outcome_index["up"]],
            "down_token": token_ids[outcome_index["down"]],
            "target": target,
            "final_price": final_price,
            "fee_rate": fee_rate,
            "resolution_source": resolution_source,
        }, None
    except (KeyError, TypeError, ValueError, IndexError, json.JSONDecodeError) as error:
        return None, str(error)


def fetch_history(token_id, start, end, bucket_seconds):
    params = {"token_id": token_id, "start": start, "end": end + 120,
              "bucket_seconds": bucket_seconds}
    points = []
    cursor_seen = set()
    while True:
        query = urllib.parse.urlencode(params)
        response = request_json(HISTORY + "?" + query)
        points.extend(response.get("data") or [])
        cursor = (response.get("pagination") or {}).get("next_cursor")
        if not cursor:
            break
        if cursor in cursor_seen:
            raise RuntimeError("Repeated price-history pagination cursor")
        cursor_seen.add(cursor)
        params["cursor"] = cursor
    return points


def fetch_market_history(market, fast_cutoff):
    histories = {"5m": {}, "1m": {}}
    errors = []
    for side in ("up", "down"):
        try:
            histories["5m"][side] = fetch_history(
                market[f"{side}_token"], market["start"], market["end"], BUCKET)
        except RuntimeError as error:
            errors.append(f"{side}: {error}")
        if market["start"] >= fast_cutoff:
            try:
                histories["1m"][side] = fetch_history(
                    market[f"{side}_token"], market["start"], market["end"], FAST_BUCKET)
            except RuntimeError as error:
                errors.append(f"{side} 1m: {error}")
    market["histories"] = histories
    market["history_errors"] = errors
    return market


def fetch_binance_candles(start, end, workers):
    page_milliseconds = 1000 * 60_000
    intervals = [(cursor, min(cursor + page_milliseconds, end * 1000))
                 for cursor in range(start * 1000, end * 1000, page_milliseconds)]
    urls = []
    for start_ms, end_ms in intervals:
        params = {"symbol": "BTCUSDT", "interval": "1m",
                  "startTime": start_ms, "endTime": end_ms, "limit": 1000}
        urls.append(BINANCE + "?" + urllib.parse.urlencode(params))
    rows = []
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, workers)) as pool:
        futures = {pool.submit(request_json, url): url for url in urls}
        for future in concurrent.futures.as_completed(futures):
            try:
                rows.extend(future.result())
            except RuntimeError as error:
                errors.append(str(error))
    candles = {}
    for row in rows:
        if len(row) >= 5:
            close_time = int(row[0]) // 1000 + 60
            close = float(row[4])
            if start < close_time <= end and close > 0:
                candles[close_time] = close
    return sorted(candles.items()), errors


def fetch_coinbase_candles(start, end, workers):
    chunk_seconds = 300 * 60
    intervals = [(cursor, min(cursor + chunk_seconds, end))
                 for cursor in range(start, end, chunk_seconds)]
    urls = []
    for start_time, end_time in intervals:
        params = {
            "granularity": 60,
            "start": dt.datetime.fromtimestamp(start_time, dt.timezone.utc).isoformat(),
            "end": dt.datetime.fromtimestamp(end_time, dt.timezone.utc).isoformat(),
        }
        urls.append("https://api.exchange.coinbase.com/products/BTC-USD/candles?"
                    + urllib.parse.urlencode(params))
    rows = []
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, workers)) as pool:
        futures = [pool.submit(request_json, url) for url in urls]
        for future in concurrent.futures.as_completed(futures):
            try:
                rows.extend(future.result())
            except RuntimeError as error:
                errors.append(str(error))
    candles = {}
    for row in rows:
        if len(row) >= 5:
            close_time = int(row[0]) + 60
            close = float(row[4])
            if start < close_time <= end and close > 0:
                candles[close_time] = close
    return sorted(candles.items()), errors


def has_usable_history(points):
    for point in points:
        try:
            resolution = int(point.get("resolution_seconds", 0))
            price = float(point.get("price"))
        except (TypeError, ValueError):
            continue
        if resolution > 0 and 0 < price < 1:
            return True
    return False


def price_history_coverage(markets, history_key):
    with_up = []
    with_down = []
    with_both = []
    for market in markets:
        history = market.get("histories", {}).get(history_key, {})
        up = has_usable_history(history.get("up", []))
        down = has_usable_history(history.get("down", []))
        if up:
            with_up.append(market)
        if down:
            with_down.append(market)
        if up and down:
            with_both.append(market)

    def market_range(rows):
        if not rows:
            return {"first_start_utc": None, "last_start_utc": None}
        return {
            "first_start_utc": dt.datetime.fromtimestamp(
                min(market["start"] for market in rows), dt.timezone.utc).isoformat(),
            "last_start_utc": dt.datetime.fromtimestamp(
                max(market["start"] for market in rows), dt.timezone.utc).isoformat(),
        }

    return {
        "markets_with_up_history": len(with_up),
        "markets_with_down_history": len(with_down),
        "markets_with_both_sides": len(with_both),
        **market_range(with_both),
    }


def acquire(days=90, fast_days=7, workers=12, end_timestamp=None):
    now = int(time.time()) if end_timestamp is None else int(end_timestamp)
    end = now // 3600 * 3600
    start = end - days * 86400
    fast_cutoff = end - min(fast_days, days) * 86400
    raw_by_slug = {}
    metadata_errors = []
    for label, step in (("15m", 900), ("1h", 3600)):
        slugs = market_slugs(start, end, step, label)
        found, errors = fetch_market_metadata(slugs)
        raw_by_slug.update(found)
        metadata_errors.extend(errors)
        print(f"Gamma {label}: {len(found)}/{len(slugs)} markets", flush=True)

    markets = []
    exclusions = {}
    for label, step in (("15m", 900), ("1h", 3600)):
        for slug in market_slugs(start, end, step, label):
            raw = raw_by_slug.get(slug)
            if raw is None:
                exclusions["market metadata unavailable"] = exclusions.get("market metadata unavailable", 0) + 1
                continue
            market, reason = market_resolution(raw, step)
            if reason:
                exclusions[reason] = exclusions.get(reason, 0) + 1
            else:
                markets.append(market)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch_market_history, market, fast_cutoff) for market in markets]
        loaded = []
        for index, future in enumerate(concurrent.futures.as_completed(futures), 1):
            try:
                loaded.append(future.result())
            except RuntimeError as error:
                exclusions[str(error)] = exclusions.get(str(error), 0) + 1
            if index % 250 == 0 or index == len(futures):
                print(f"Price history: {index}/{len(futures)} markets", flush=True)
    loaded.sort(key=lambda market: (market["start"], market["end"]))
    history_errors = sum(len(market.get("history_errors", [])) for market in loaded)
    candles, binance_errors = fetch_binance_candles(start, end, workers)
    candle_provider = "Binance BTCUSDT"
    coinbase_errors = []
    if not candles:
        candles, coinbase_errors = fetch_coinbase_candles(start, end, workers)
        candle_provider = "Coinbase BTC-USD"
    print(f"BTC candles: {len(candles)} one-minute closes from {candle_provider}", flush=True)
    if not candles:
        raise RuntimeError("No one-minute BTC candles were retrieved from Binance or Coinbase")
    candle_errors = binance_errors + coinbase_errors
    market_ranges = {}
    for label, step in (("15m", 900), ("1h", 3600)):
        range_markets = [market for market in loaded
                         if market["end"] - market["start"] == step]
        if range_markets:
            market_ranges[label] = {
                "count": len(range_markets),
                "first_start_utc": dt.datetime.fromtimestamp(
                    min(market["start"] for market in range_markets),
                    dt.timezone.utc).isoformat(),
                "last_start_utc": dt.datetime.fromtimestamp(
                    max(market["start"] for market in range_markets),
                    dt.timezone.utc).isoformat(),
            }
    coverage = {
        "requested_start_utc": dt.datetime.fromtimestamp(start, dt.timezone.utc).isoformat(),
        "requested_end_utc": dt.datetime.fromtimestamp(end, dt.timezone.utc).isoformat(),
        "requested_days": days,
        "fast_history_days": min(fast_days, days),
        "metadata_errors": len(metadata_errors),
        "price_history_errors": history_errors,
        "candle_errors": len(candle_errors),
        "binance_errors": len(binance_errors),
        "coinbase_errors": len(coinbase_errors),
        "candle_provider": candle_provider,
        "candidate_markets": sum((end - start) // step for step in INTERVALS.values()),
        "resolved_chainlink_markets": len(loaded),
        "markets_15m": sum(m["end"] - m["start"] == 900 for m in loaded),
        "markets_1h": sum(m["end"] - m["start"] == 3600 for m in loaded),
        "market_ranges": market_ranges,
        "price_history": {
            "5m": price_history_coverage(loaded, "5m"),
            "1m": price_history_coverage(loaded, "1m"),
        },
        "one_minute_candles": len(candles),
        "exclusions": exclusions,
    }
    return loaded, candles, coverage


def latest_price(points, timestamp, max_age):
    usable = [point for point in points
              if int(point.get("resolution_seconds", 0)) > 0
              and int(point.get("timestamp", 0)) <= timestamp]
    if not usable:
        return None
    point = max(usable, key=lambda row: int(row["timestamp"]))
    age = timestamp - int(point["timestamp"])
    if age < 0 or age > max_age:
        return None
    try:
        price = float(point["price"])
    except (TypeError, ValueError):
        return None
    if not 0 < price < 1:
        return None
    return price, age


def spot_at(candles, timestamp):
    low, high = 0, len(candles)
    while low < high:
        middle = (low + high) // 2
        if candles[middle][0] <= timestamp:
            low = middle + 1
        else:
            high = middle
    return candles[low - 1] if low else None


def log_return_at(candles, timestamp, lookback):
    current = spot_at(candles, timestamp)
    prior = spot_at(candles, timestamp - lookback)
    if not current or not prior:
        return None
    return math.log(current[1] / prior[1])


def realized_sigma_per_minute(candles, timestamp, window=60):
    left = bisect.bisect_left(candles, (timestamp - window * 60, 0.0))
    right = bisect.bisect_right(candles, (timestamp, float("inf")))
    points = candles[left:right]
    returns = [math.log(points[i][1] / points[i - 1][1])
               for i in range(1, len(points))
               if points[i][0] - points[i - 1][0] <= 120]
    if len(returns) < 30:
        return None
    return statistics.pstdev(returns)


def brownian_up_probability(spot, target, sigma_per_minute, remaining_minutes,
                            twap_seconds=60):
    if spot is None or target is None or spot <= 0 or target <= 0 or remaining_minutes <= 0:
        return None
    if sigma_per_minute is None or sigma_per_minute <= 1e-12:
        return 1.0 if spot > target else 0.0 if spot < target else 0.5
    twap_minutes = max(0.0, twap_seconds / 60.0)
    if remaining_minutes >= twap_minutes:
        effective_minutes = max(remaining_minutes - 2 * twap_minutes / 3, 1e-6)
    else:
        effective_minutes = max(remaining_minutes / 3, 1e-6)
    z_score = math.log(spot / target) / (sigma_per_minute * math.sqrt(effective_minutes))
    return statistics.NormalDist().cdf(z_score)


def quote_state(price, terminal=None):
    if terminal == "down":
        return 0
    if terminal == "up":
        return MARKOV_STATES - 1
    price = min(0.999999, max(0.000001, float(price)))
    return 1 + min(9, int(price * 10))


def build_markov_matrix(prior_markets, duration, history_key="5m",
                        bucket_seconds=BUCKET, alpha=0.25, minimum_transitions=1000):
    counts = [[0.0] * MARKOV_STATES for _ in range(MARKOV_STATES)]
    transition_count = 0
    for market in prior_markets:
        if market["end"] - market["start"] != duration:
            continue
        points = []
        for point in market.get("histories", {}).get(history_key, {}).get("up", []):
            if int(point.get("resolution_seconds", 0)) <= 0:
                continue
            timestamp = int(point.get("timestamp", 0))
            if timestamp >= market["end"]:
                continue
            try:
                price = float(point["price"])
            except (TypeError, ValueError):
                continue
            points.append((timestamp, quote_state(price)))
        points.sort()
        if not points:
            continue
        points.append((market["end"], quote_state(None, market["winner"])))
        for (t1, state1), (t2, state2) in zip(points, points[1:]):
            if 0 < t2 - t1 <= 2 * bucket_seconds + 10:
                counts[state1][state2] += 1
                transition_count += 1

    if transition_count < minimum_transitions:
        return None

    matrix = []
    for state, row in enumerate(counts):
        if state in (0, MARKOV_STATES - 1):
            values = [0.0] * MARKOV_STATES
            values[state] = 1.0
        else:
            total = sum(row)
            values = [(count + alpha) / (total + alpha * MARKOV_STATES)
                      for count in row]
        matrix.append(values)
    return matrix


def markov_up_probability(matrix, current_price, steps):
    if matrix is None or current_price is None or steps <= 0:
        return None
    state = quote_state(current_price)
    distribution = [0.0] * MARKOV_STATES
    distribution[state] = 1.0
    for _ in range(steps):
        distribution = [
            sum(distribution[i] * matrix[i][j] for i in range(MARKOV_STATES))
            for j in range(MARKOV_STATES)
        ]
    unresolved = sum(distribution[1:-1])
    return min(1.0, max(0.0, distribution[-1] + unresolved * 0.5))


def fee_adjusted_cost(quote, fee_rate, slippage):
    if quote is None or not 0 < quote < 1:
        return None
    fill_price = min(0.999999, quote + slippage)
    cost = fill_price + fee_rate * fill_price * (1 - fill_price)
    return cost if cost < 1 else None


def kelly_fraction(probability, cost):
    if probability is None or cost is None or cost >= 1:
        return 0.0
    return max(0.0, min(1.0, (probability - cost) / (1 - cost)))


def make_entry(market, candles, slot_name, offset, granularity):
    timestamp = market["start"] + offset
    max_age = granularity + 30
    series = market["histories"].get("1m" if granularity == 60 else "5m", {})
    up = latest_price(series.get("up", []), timestamp, max_age)
    down = latest_price(series.get("down", []), timestamp, max_age)
    current_spot = spot_at(candles, timestamp)
    spot = current_spot[1] if current_spot else None
    return_5m = log_return_at(candles, timestamp, 300)
    hour = dt.datetime.fromtimestamp(market["start"], dt.timezone.utc).hour
    weekday = dt.datetime.fromtimestamp(market["start"], dt.timezone.utc).weekday()
    return {
        "start": market["start"],
        "end": market["end"],
        "settled_at": market["settled_at"],
        "timestamp": timestamp,
        "slot": slot_name,
        "granularity": granularity,
        "winner_up": market["winner"] == "up",
        "target": market["target"],
        "spot": spot,
        "return_5m": return_5m,
        "above_target": None if spot is None else spot >= market["target"],
        "weekday": weekday,
        "hour": hour,
        "fee_rate": market["fee_rate"],
        "up_quote": up[0] if up else None,
        "down_quote": down[0] if down else None,
        "quote_age": {"up": up[1] if up else None, "down": down[1] if down else None},
        "market": market,
    }


def smoothed_probability(rows, predicate, global_rate, prior_strength=20.0):
    matching = [row for row in rows if predicate(row)]
    wins = sum(row["winner_up"] for row in matching)
    return (wins + prior_strength * global_rate) / (len(matching) + prior_strength)


def settled_before(records, lower_bound, cutoff):
    return [record for record in records
            if lower_bound <= record["settled_at"] < cutoff]


def training_start(row):
    return row["timestamp"] - TRAIN_DAYS * 86400


def build_predictions(markets, candles, slippage=FEE_BUFFER_CENTS):
    frames = {}
    all_frames = []
    frames_by_group = {}
    markets_by_duration = {}
    for market in markets:
        duration = market["end"] - market["start"]
        markets_by_duration.setdefault(duration, []).append(market)
        for slot_name, offset, granularity in SLOTS[duration]:
            frame = make_entry(market, candles, slot_name, offset, granularity)
            frame["duration"] = duration
            frames[(market["start"], duration, slot_name)] = frame
            all_frames.append(frame)
            frames_by_group.setdefault((duration, slot_name), []).append(frame)
    for grouped in frames_by_group.values():
        grouped.sort(key=lambda item: item["start"])
    for grouped in markets_by_duration.values():
        grouped.sort(key=lambda item: item["start"])
    frame_starts_by_group = {
        key: [row["start"] for row in grouped]
        for key, grouped in frames_by_group.items()
    }
    market_starts_by_duration = {
        key: [row["start"] for row in grouped]
        for key, grouped in markets_by_duration.items()
    }

    predictions = []
    first_test_day = min((m["start"] for m in markets), default=0) + TRAIN_DAYS * 86400
    day_cache = {}
    for frame in sorted(all_frames, key=lambda item: (item["timestamp"], item["duration"])):
        day = frame["timestamp"] - frame["timestamp"] % 86400
        if day < first_test_day:
            continue
        duration = frame["duration"]
        lower_bound = training_start(frame)
        grouped_frames = frames_by_group[(duration, frame["slot"])]
        frame_starts = frame_starts_by_group[(duration, frame["slot"])]
        frame_left = bisect.bisect_left(frame_starts, lower_bound)
        frame_right = bisect.bisect_left(frame_starts, day)
        prior_frames = settled_before(grouped_frames[frame_left:frame_right], lower_bound, day)
        grouped_markets = markets_by_duration[duration]
        market_starts = market_starts_by_duration[duration]
        market_left = bisect.bisect_left(market_starts, lower_bound)
        market_right = bisect.bisect_left(market_starts, day)
        prior_markets = settled_before(
            grouped_markets[market_left:market_right], lower_bound, day)
        global_rate = (sum(row["winner_up"] for row in prior_frames) + 10) / (len(prior_frames) + 20)
        seasonal = smoothed_probability(
            prior_frames,
            lambda row: row["weekday"] == frame["weekday"] and row["hour"] == frame["hour"],
            global_rate)
        if frame["above_target"] is None or frame["return_5m"] is None:
            btc_state = None
        else:
            trend = 1 if frame["return_5m"] > 0 else -1 if frame["return_5m"] < 0 else 0
            btc_state = smoothed_probability(
                prior_frames,
                lambda row: row["above_target"] == frame["above_target"]
                and row["return_5m"] is not None
                and (1 if row["return_5m"] > 0 else -1 if row["return_5m"] < 0 else 0) == trend,
                global_rate)
        history_key = "1m" if frame["granularity"] == FAST_BUCKET else "5m"
        cache_key = (duration, day, frame["granularity"])
        if cache_key not in day_cache:
            day_cache[cache_key] = build_markov_matrix(
                prior_markets, duration, history_key, frame["granularity"])
        matrix = day_cache[cache_key]
        remaining = max(0, frame["end"] - frame["timestamp"])
        steps = max(1, math.ceil(remaining / frame["granularity"]))
        markov = markov_up_probability(matrix, frame["up_quote"], steps)
        sigma = realized_sigma_per_minute(candles, frame["timestamp"])
        remaining_minutes = remaining / 60
        brownian = brownian_up_probability(
            frame["spot"], frame["target"], sigma, remaining_minutes)
        market_probability = None
        if frame["up_quote"] and frame["down_quote"]:
            total = frame["up_quote"] + frame["down_quote"]
            if total > 0:
                market_probability = frame["up_quote"] / total
        probabilities = {
            "market": market_probability,
            "brownian": brownian,
            "markov": markov,
            "time-of-week": seasonal,
            "btc-state": btc_state,
        }
        costs = {
            "up": fee_adjusted_cost(frame["up_quote"], frame["fee_rate"], slippage),
            "down": fee_adjusted_cost(frame["down_quote"], frame["fee_rate"], slippage),
        }
        predictions.append({
            "start": frame["start"],
            "day": day,
            "duration": duration,
            "slot": frame["slot"],
            "winner_up": frame["winner_up"],
            "probabilities": probabilities,
            "costs": costs,
            "up_quote": frame["up_quote"],
            "down_quote": frame["down_quote"],
            "quote_age": frame["quote_age"],
            "market": frame["market"],
        })
    return predictions


def trade_for_probability(probability_up, costs):
    if probability_up is None or costs.get("up") is None or costs.get("down") is None:
        return None
    opportunities = [
        ("up", probability_up, costs["up"]),
        ("down", 1 - probability_up, costs["down"]),
    ]
    side, probability, cost = max(opportunities, key=lambda item: item[1] - item[2])
    if probability <= cost:
        return None
    return side, probability, cost


def realized_net(winner_up, side, cost, stake=1.0):
    won = winner_up if side == "up" else not winner_up
    return stake * ((1 / cost - 1) if won else -1)


def daily_bootstrap_mean_interval(rows, value_fn, samples=500):
    by_day = {}
    for row in rows:
        value = value_fn(row)
        if value is not None:
            day = dt.datetime.fromtimestamp(row["start"], dt.timezone.utc).date().isoformat()
            group = by_day.setdefault(day, [0.0, 0])
            group[0] += value
            group[1] += 1
    days = list(by_day.values())
    if len(days) < 2:
        return None
    rng = random.Random(20261222)
    values = []
    for _ in range(samples):
        chosen = [days[rng.randrange(len(days))] for _ in days]
        count = sum(group[1] for group in chosen)
        values.append(sum(group[0] for group in chosen) / count)
    values.sort()
    return [values[int(0.025 * (len(values) - 1))],
            values[int(0.975 * (len(values) - 1))]]


def model_metrics(rows, model):
    usable = [row for row in rows if row["probabilities"].get(model) is not None]
    if not usable:
        return {"n": 0}
    labels = [1.0 if row["winner_up"] else 0.0 for row in usable]
    probabilities = [min(1 - 1e-9, max(1e-9, row["probabilities"][model])) for row in usable]
    brier = statistics.mean((p - y) ** 2 for p, y in zip(probabilities, labels))
    logloss = statistics.mean(-(y * math.log(p) + (1 - y) * math.log(1 - p))
                              for p, y in zip(probabilities, labels))
    out = {
        "n": len(usable),
        "up_rate": statistics.mean(labels),
        "accuracy": statistics.mean((p >= 0.5) == bool(y)
                                    for p, y in zip(probabilities, labels)),
        "brier": brier,
        "log_loss": logloss,
    }
    baseline = [row for row in usable if row["probabilities"].get("market") is not None]
    if model != "market" and baseline:
        out["brier_delta_vs_market"] = statistics.mean(
            (row["probabilities"][model] - (1.0 if row["winner_up"] else 0.0)) ** 2
            - (row["probabilities"]["market"] - (1.0 if row["winner_up"] else 0.0)) ** 2
            for row in baseline)
        out["brier_delta_95pct_day_bootstrap"] = daily_bootstrap_mean_interval(
            [row for row in baseline if row["probabilities"].get(model) is not None],
            lambda row: (row["probabilities"][model] - (1.0 if row["winner_up"] else 0.0)) ** 2
            - (row["probabilities"]["market"] - (1.0 if row["winner_up"] else 0.0)) ** 2)

    trades = []
    for row in usable:
        trade = trade_for_probability(row["probabilities"][model], row["costs"])
        if trade:
            side, _, cost = trade
            trades.append((row, side, cost))
    if trades:
        pnl = sum(realized_net(row["winner_up"], side, cost) for row, side, cost in trades)
        trade_net = [
            {
                "start": row["start"],
                "net_per_dollar": realized_net(row["winner_up"], side, cost),
            }
            for row, side, cost in trades
        ]
        out["edge_trades"] = len(trades)
        out["edge_win_rate"] = statistics.mean(
            (row["winner_up"] if side == "up" else not row["winner_up"])
            for row, side, _ in trades)
        out["edge_net_per_dollar"] = pnl / len(trades)
        out["edge_roi"] = pnl / len(trades)
        out["edge_net_per_dollar_95pct_day_bootstrap"] = daily_bootstrap_mean_interval(
            trade_net, lambda row: row["net_per_dollar"])
    else:
        out.update({"edge_trades": 0, "edge_win_rate": None,
                    "edge_net_per_dollar": None, "edge_roi": None,
                    "edge_net_per_dollar_95pct_day_bootstrap": None})

    out["kelly"] = {}
    for name, multiplier, cap in (("full", 1.0, 1.0), ("quarter_cap_1pct", 0.25, 0.01)):
        balance = KELLY_BANKROLL
        peak = balance
        max_drawdown = 0.0
        bet_count = 0
        for row in usable:
            trade = trade_for_probability(row["probabilities"][model], row["costs"])
            if not trade:
                continue
            side, probability, cost = trade
            fraction = min(cap, kelly_fraction(probability, cost) * multiplier)
            if fraction <= 0:
                continue
            stake = balance * fraction
            balance += realized_net(row["winner_up"], side, cost, stake)
            bet_count += 1
            peak = max(peak, balance)
            max_drawdown = max(max_drawdown, (peak - balance) / peak if peak else 1.0)
        out["kelly"][name] = {
            "bets": bet_count,
            "ending_bankroll": balance,
            "return_pct": (balance / KELLY_BANKROLL - 1) * 100,
            "max_drawdown_pct": max_drawdown * 100,
        }
    return out


def martingale_metrics(rows, base_stake=1.0, max_doubles=5):
    usable = [row for row in rows
              if row["probabilities"].get("market") is not None
              and row["costs"].get("up") is not None
              and row["costs"].get("down") is not None]
    strategies = {"flat": {"stake": base_stake, "losses": 0},
                  "martingale_cap_32": {"stake": base_stake, "losses": 0}}
    for row in usable:
        favourite = "up" if row["probabilities"]["market"] >= 0.5 else "down"
        cost = row["costs"][favourite]
        won = row["winner_up"] if favourite == "up" else not row["winner_up"]
        for name, state in strategies.items():
            stake = base_stake if name == "flat" else base_stake * min(2 ** state["losses"], 2 ** max_doubles)
            state.setdefault("pnl", 0.0)
            state.setdefault("spent", 0.0)
            state.setdefault("max_stake", 0.0)
            state.setdefault("loss_streak", 0)
            state.setdefault("max_loss_streak", 0)
            state.setdefault("equity", 0.0)
            state.setdefault("peak", 0.0)
            state.setdefault("max_drawdown", 0.0)
            net = realized_net(row["winner_up"], favourite, cost, stake)
            state["pnl"] += net
            state["spent"] += stake
            state["equity"] += net
            state["peak"] = max(state["peak"], state["equity"])
            state["max_drawdown"] = max(state["max_drawdown"], state["peak"] - state["equity"])
            state["max_stake"] = max(state["max_stake"], stake)
            if won:
                state["loss_streak"] = 0
            else:
                state["loss_streak"] += 1
                state["max_loss_streak"] = max(state["max_loss_streak"], state["loss_streak"])
        strategies["martingale_cap_32"]["losses"] = min(
            strategies["martingale_cap_32"]["losses"] + 1, max_doubles) if not won else 0
    return {
        name: {
            "bets": len(usable),
            "net_pnl": state.get("pnl", 0.0),
            "dollars_spent": state.get("spent", 0.0),
            "net_per_dollar_spent": (state.get("pnl", 0.0) / state["spent"]
                                     if state.get("spent") else None),
            "max_stake": state.get("max_stake", 0.0),
            "max_consecutive_losses": state.get("max_loss_streak", 0),
            "max_drawdown_dollars": state.get("max_drawdown", 0.0),
        }
        for name, state in strategies.items()
    }


def summarize(predictions, coverage, slippage_cents):
    groups = []
    for duration, label in ((900, "15m"), (3600, "1h")):
        slots = sorted({row["slot"] for row in predictions if row["duration"] == duration})
        for slot in slots:
            rows = sorted((row for row in predictions
                           if row["duration"] == duration and row["slot"] == slot),
                          key=lambda row: (row["start"], row["timestamp"] if "timestamp" in row else 0))
            sensitivity = {}
            for cents in (0.0, 1.0, 3.0):
                slip = cents / 100
                repriced = []
                for row in rows:
                    fee_rate = row["market"]["fee_rate"]
                    repriced.append({
                        **row,
                        "costs": {
                            "up": fee_adjusted_cost(row["up_quote"], fee_rate, slip),
                            "down": fee_adjusted_cost(row["down_quote"], fee_rate, slip),
                        },
                    })
                sensitivity[f"{cents:g}c"] = {}
                for model in MODELS:
                    metrics = model_metrics(repriced, model)
                    sensitivity[f"{cents:g}c"][model] = {
                        "edge_trades": metrics["edge_trades"],
                        "edge_net_per_dollar": metrics["edge_net_per_dollar"],
                        "quarter_kelly_return_pct": metrics["kelly"]["quarter_cap_1pct"]["return_pct"],
                    }
            groups.append({
                "horizon": label,
                "entry": slot,
                "n": len(rows),
                "models": {model: model_metrics(rows, model) for model in MODELS},
                "market_favorite": martingale_metrics(rows),
                "cost_sensitivity": sensitivity,
            })
    return {
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "method": {
            "walk_forward_training_days": TRAIN_DAYS,
            "market_history_bucket_seconds": BUCKET,
            "recent_market_history_bucket_seconds": FAST_BUCKET,
            "slippage_buffer_cents": slippage_cents * 100,
            "fee_cost": "published taker rate * price * (1 - price)",
            "kelly": "probability-based stake fraction; quarter Kelly capped at 1% of bankroll",
            "settlement": "resolved outcome cross-checked against published Chainlink TWAP target/final values",
        },
        "coverage": coverage,
        "groups": groups,
    }


def md_cell(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}"


def render_report(result):
    coverage = result["coverage"]
    history_5m = coverage["price_history"]["5m"]
    history_1m = coverage["price_history"]["1m"]

    def history_coverage_text(item):
        if item["markets_with_both_sides"] == 0:
            return "no paired Up/Down histories"
        return (
            f"{item['markets_with_both_sides']} markets with paired Up/Down histories "
            f"({item['first_start_utc']} to {item['last_start_utc']})"
        )

    lines = [
        "# BTC Up/Down walk-forward research",
        "",
        f"Run generated {result['created_utc']}. This is a paper simulation; it places no orders.",
        "",
        "## Data and design",
        "",
        f"- Period requested: {coverage['requested_start_utc']} to {coverage['requested_end_utc']} "
        f"({coverage['requested_days']} days).",
        f"- Resolved Chainlink-TWAP markets validated: {coverage['resolved_chainlink_markets']} "
        f"({coverage['markets_15m']} 15-minute; {coverage['markets_1h']} hourly).",
        f"- Resolved 15-minute market starts span {coverage['market_ranges']['15m']['first_start_utc']} "
        f"to {coverage['market_ranges']['15m']['last_start_utc']}; hourly market starts span "
        f"{coverage['market_ranges']['1h']['first_start_utc']} to "
        f"{coverage['market_ranges']['1h']['last_start_utc']}.",
        f"- Polymarket 5-minute history: {history_coverage_text(history_5m)}; "
        f"1-minute history: {history_coverage_text(history_1m)}.",
        f"- One-minute {coverage['candle_provider']} closes: {coverage['one_minute_candles']}.",
        f"- Five-minute market history is requested across the sample; actual availability varies "
        f"by market. One-minute market history is requested for the latest {coverage['fast_history_days']} "
        "days. Historical second-level order books are unavailable.",
        f"- First {TRAIN_DAYS} days are training-only. Each test-day model uses at most the preceding "
        f"{TRAIN_DAYS} days; the test data is never used to fit that day's forecasts.",
        f"- BTC spot is {coverage['candle_provider']}, not the Chainlink TWAP settlement stream. "
        "Opening target and final price come from Gamma event metadata.",
        "- Historical Data API prices are not archived executable asks. Net simulations add a "
        f"{result['method']['slippage_buffer_cents']:.1f}¢ price buffer and the market's published "
        "taker fee; real fills can be worse.",
        "- The Brownian model assumes zero drift and estimates volatility from the preceding 60 "
        "one-minute BTC returns. The Markov model propagates 5-minute states, or 1-minute states "
        "for late-entry tests, using only earlier resolved markets and requiring at least 1,000 "
        "training transitions. The time-of-week and BTC-state models use smoothed historical "
        "conditional outcome rates.",
        "",
        "## Forecast quality and simulated entries",
        "",
        "Brier score and log loss are proper probability scores (lower is better). Accuracy is "
        "not profitability. Edge trades are taken only where the forecast beats estimated share "
        "cost after the fee and slippage buffer; P&L is net per dollar spent. The net P&L "
        "interval resamples days with trades. Market and Markov models require usable "
        "fine-grained quotes, so their sample counts can be smaller than spot/outcome models, "
        "which use the full test window. Brier deltas use only matched market/model observations.",
        "",
        "|Horizon|Entry|Model|N|Accuracy|Brier|Log loss|Brier Δ vs market (day-bootstrap 95% CI)|Edge bets|Win rate|Net / $ spent (day-bootstrap 95% CI)|",
        "|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|",
    ]
    for group in result["groups"]:
        for model in MODELS:
            metric = group["models"][model]
            interval = metric.get("brier_delta_95pct_day_bootstrap")
            interval_text = "—" if not interval else f"[{interval[0]:.4f}, {interval[1]:.4f}]"
            net_interval = metric.get("edge_net_per_dollar_95pct_day_bootstrap")
            net_interval_text = "—" if not net_interval else (
                f"[{net_interval[0]:.4f}, {net_interval[1]:.4f}]")
            lines.append(
                f"|{group['horizon']}|{group['entry']}|{model}|{metric.get('n', 0)}|"
                f"{md_cell(metric.get('accuracy'))}|{md_cell(metric.get('brier'))}|"
                f"{md_cell(metric.get('log_loss'))}|"
                f"{md_cell(metric.get('brier_delta_vs_market'))} {interval_text}|"
                f"{metric.get('edge_trades', 0)}|{md_cell(metric.get('edge_win_rate'))}|"
                f"{md_cell(metric.get('edge_net_per_dollar'))} {net_interval_text}|"
            )
    lines.extend([
        "",
        "### Transaction-cost sensitivity",
        "",
        "Net-per-dollar and quarter-Kelly returns under fee-only, +1¢, and +3¢ entry-price "
        "buffers. The history contains no archived asks, so even fee-only is an optimistic bound.",
        "",
        "|Horizon|Entry|Model|Net / $ at 0¢|at 1¢|at 3¢|Quarter Kelly return at 0¢|at 1¢|at 3¢|",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for group in result["groups"]:
        for model in MODELS:
            scenarios = group["cost_sensitivity"]
            values = [scenarios[f"{cents}c"][model] for cents in ("0", "1", "3")]
            roi = [md_cell(item["edge_net_per_dollar"]) for item in values]
            kelly_return = [f"{item['quarter_kelly_return_pct']:.2f}%" for item in values]
            lines.append(
                f"|{group['horizon']}|{group['entry']}|{model}|"
                f"{roi[0]}|{roi[1]}|{roi[2]}|"
                f"{kelly_return[0]}|{kelly_return[1]}|{kelly_return[2]}|"
            )
    lines.extend([
        "",
        "## Kelly and Martingale sizing",
        "",
        "Kelly is a stake-sizing rule, not a way to price a contract or create predictive edge. "
        "The table compounds only out-of-sample model forecasts in a separate $1,000 hypothetical "
        "account for each horizon/entry/model. Full Kelly is uncapped; quarter Kelly is capped at "
        "1% of current bankroll. These results still depend on unverified historical fills and "
        "probability calibration.",
        "",
        "|Horizon|Entry|Model|Full Kelly return|Full max drawdown|Quarter Kelly bets|Quarter return|Quarter max drawdown|",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ])
    for group in result["groups"]:
        for model in MODELS:
            metric = group["models"][model]
            full = metric.get("kelly", {}).get("full", {})
            quarter = metric.get("kelly", {}).get("quarter_cap_1pct", {})
            lines.append(
                f"|{group['horizon']}|{group['entry']}|{model}|"
                f"{full.get('return_pct', 0):.2f}%|{full.get('max_drawdown_pct', 0):.2f}%|"
                f"{quarter.get('bets', 0)}|{quarter.get('return_pct', 0):.2f}%|"
                f"{quarter.get('max_drawdown_pct', 0):.2f}%|"
            )
    lines.extend([
        "",
        "### Favorite-bet Martingale comparison",
        "",
        "Each market's favorite is bet at the sampled quote. The capped Martingale doubles "
        "the cash stake after a loss up to $32, resetting after a win; it does not change the "
        "chosen side or improve the forecast.",
        "",
        "|Horizon|Entry|Bets|Flat $1 net|Martingale net|Max stake|Max loss streak|Max drawdown|",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for group in result["groups"]:
        mart = group["market_favorite"]
        flat = mart["flat"]
        doubled = mart["martingale_cap_32"]
        lines.append(
            f"|{group['horizon']}|{group['entry']}|{flat['bets']}|"
            f"${flat['net_pnl']:.2f}|${doubled['net_pnl']:.2f}|"
            f"${doubled['max_stake']:.2f}|{doubled['max_consecutive_losses']}|"
            f"${doubled['max_drawdown_dollars']:.2f}|"
        )
    best_edge = None
    for group in result["groups"]:
        for model in MODELS:
            metric = group["models"][model]
            net = metric.get("edge_net_per_dollar")
            if net is not None and (best_edge is None or net > best_edge[2]["edge_net_per_dollar"]):
                best_edge = (group, model, metric)
    best_martingale = max(
        result["groups"],
        key=lambda group: group["market_favorite"]["martingale_cap_32"]["net_pnl"],
        default=None,
    )
    lines.extend([
        "",
        "## Coverage and exclusions",
        "",
        f"- Candidate windows: {coverage['candidate_markets']}; validated resolved markets: "
        f"{coverage['resolved_chainlink_markets']}.",
        f"- Metadata request errors: {coverage['metadata_errors']}; price-history errors: "
        f"{coverage['price_history_errors']}; Binance candle request errors: "
        f"{coverage['binance_errors']}; Coinbase candle request errors: "
        f"{coverage['coinbase_errors']}. Coinbase fallback supplied the BTC series.",
        "- Any window without resolved binary outcomes, matching Chainlink TWAP rule/source, "
        "published target/final values, or usable historical quotes is excluded and counted in "
        "the accompanying JSON.",
        "",
        "## Interpretation",
        "",
        "Use this pilot to check whether models add calibrated information to the market price, "
        f"not to select a live betting rule. The {coverage['requested_days']}-day sample contains "
        f"about {coverage['requested_days'] / 7:.1f} weekly cycles, "
        "markets overlap in time, exchange spot is a proxy for Chainlink, and Data API history is not "
        "an order-book replay. Day-cluster bootstrap intervals are descriptive, not a guarantee "
        "of future performance. Do not infer a repeatable time-of-week edge or deploy Kelly from "
        "this sample alone.",
        "",
    ])
    if best_edge:
        group, model, metric = best_edge
        interval = metric.get("edge_net_per_dollar_95pct_day_bootstrap")
        interval_text = "not estimable" if not interval else (
            f"[{interval[0]:.4f}, {interval[1]:.4f}]")
        brier_interval = metric.get("brier_delta_95pct_day_bootstrap")
        brier_text = "not estimable" if not brier_interval else (
            f"[{brier_interval[0]:.4f}, {brier_interval[1]:.4f}]")
        three_cent_net = group["cost_sensitivity"]["3c"][model]["edge_net_per_dollar"]
        lines.append(
            f"- The best in-sample post-cost cell was {group['horizon']} {group['entry']} "
            f"{model}: {metric['edge_net_per_dollar']:.3f} net per dollar over "
            f"{metric['edge_trades']} bets at the {result['method']['slippage_buffer_cents']:.1f}¢ "
            f"buffer (day-bootstrap 95% CI {interval_text}). Its matched Brier-delta CI was "
            f"{brier_text}; at a 3¢ buffer net was {md_cell(three_cent_net)}. This is a "
            "post-hoc selection across many tests, not evidence of a repeatable edge."
        )
    if best_martingale:
        martingale = best_martingale["market_favorite"]["martingale_cap_32"]
        flat = best_martingale["market_favorite"]["flat"]
        lines.append(
            f"- The highest capped-Martingale P&L cell was {best_martingale['horizon']} "
            f"{best_martingale['entry']} at ${martingale['net_pnl']:.2f} versus "
            f"${flat['net_pnl']:.2f} for flat $1 bets; it reached a "
            f"${martingale['max_stake']:.2f} stake and "
            f"${martingale['max_drawdown_dollars']:.2f} drawdown. This path-dependent "
            "comparison does not imply a positive expected value."
        )
    lines.extend([
        "",
        "Martingale changes stake size, not the conditional expected value of a bet. Its capped "
        "doubling comparison is shown against flat $1 bets on the market favorite; it can create "
        "larger drawdowns and is not a signal.",
        "",
        "## Reproduce",
        "",
        f"From this directory, run `py research_backtest.py --days {coverage['requested_days']} "
        f"--fast-days {coverage['fast_history_days']} --end-utc "
        f"\"{coverage['requested_end_utc']}\"` to recreate this window. "
        "Public responses are cached under `.cache/crypto-research/` and are excluded from Git. "
        "The script uses no credentials and never submits orders.",
        "",
        "Sources: [Gamma market API](https://docs.polymarket.com/api-reference/markets/list-markets), "
        "[Polymarket token price history](https://docs.polymarket.com/api-reference/markets/get-a-tokens-price-history), "
        "[Binance public klines](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints), "
        "[Coinbase public candles](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproductcandles).",
        "",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=90,
                        help="sample length, maximum 90 days")
    parser.add_argument("--fast-days", type=int, default=7,
                        help="recent interval for one-minute Polymarket prices")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--slippage-cents", type=float, default=1.0)
    parser.add_argument("--end-utc", help="freeze the sample end, e.g. 2026-12-22T06:00:00Z")
    args = parser.parse_args()
    if not 1 <= args.days <= MAX_SAMPLE_DAYS:
        parser.error(f"--days must be between 1 and {MAX_SAMPLE_DAYS}")
    if not 0 <= args.fast_days <= args.days:
        parser.error("--fast-days must be between 0 and --days")
    if not 1 <= args.workers <= 20:
        parser.error("--workers must be between 1 and 20")
    if args.slippage_cents < 0:
        parser.error("--slippage-cents cannot be negative")

    end_timestamp = None
    if args.end_utc:
        try:
            end_datetime = dt.datetime.fromisoformat(args.end_utc.replace("Z", "+00:00"))
            if end_datetime.tzinfo is None:
                end_datetime = end_datetime.replace(tzinfo=dt.timezone.utc)
            end_timestamp = int(end_datetime.timestamp())
        except ValueError:
            parser.error("--end-utc must be an ISO 8601 timestamp")
    markets, candles, coverage = acquire(
        args.days, args.fast_days, args.workers, end_timestamp)
    predictions = build_predictions(markets, candles, args.slippage_cents / 100)
    result = summarize(predictions, coverage, args.slippage_cents / 100)
    RESULTS_PATH.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")
    print(f"Saved {RESULTS_PATH.name} and {REPORT_PATH.name}")
    print(json.dumps(coverage, indent=2))
    print(f"Walk-forward entry forecasts: {len(predictions)}")


if __name__ == "__main__":
    main()
