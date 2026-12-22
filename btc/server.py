from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, parse_qs
import public_data
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
DB = ROOT / "samples.sqlite3"
PORT = 8765


def fetch_json(url: str):
    req = Request(url, headers={"User-Agent": "BTC-UpDown-Local/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def market_slug(now: int) -> str:
    start = now - (now % 900)
    return f"btc-updown-15m-{start}"


def fetch_market(now: int):
    market = public_data.live(now - now % 900)
    books = market['books']
    errors = [v['error'] for v in books.values() if v.get('error')]
    return {'slug': market['slug'], 'up': books.get('Up', {}).get('ask'),
            'down': books.get('Down', {}).get('ask'), 'error': '; '.join(errors) or None,
            'details': market}


def legacy_fetch_market(now: int):
    slug = market_slug(now)
    data = fetch_json(f"https://gamma-api.polymarket.com/markets?slug={slug}")
    if not data:
        return {"slug": slug, "up": None, "down": None, "error": "Current 15-minute market was not found."}
    m = data[0]
    outcomes = m.get("outcomes", [])
    prices = m.get("outcomePrices", [])
    if isinstance(outcomes, str): outcomes = json.loads(outcomes)
    if isinstance(prices, str): prices = json.loads(prices)
    mapped = {str(outcome).lower(): float(price) for outcome, price in zip(outcomes, prices)}
    return {"slug": slug, "up": mapped.get("up"), "down": mapped.get("down"), "error": None}


def take_sample():
    captured = datetime.now(timezone.utc).isoformat(timespec="seconds")
    now = int(time.time())
    window_start = now - (now % 900)
    result = {"timestamp": captured, "source_btc": "Unavailable", "btc": None,
              "market_source": "Polymarket CLOB best ask (public order book)", "market_slug": market_slug(now),
              "window_start_btc": None, "up": None, "down": None, "btc_error": None, "market_error": None}
    try:
        ticker = fetch_json("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT")
        result["btc"] = float(ticker["price"])
        result["source_btc"] = "Binance public BTCUSDT ticker (USDT proxy)"
    except Exception as binance_error:
        try:
            ticker = fetch_json("https://api.exchange.coinbase.com/products/BTC-USD/ticker")
            result["btc"] = float(ticker["price"])
            result["source_btc"] = "Coinbase Exchange public BTC-USD ticker"
        except Exception as coinbase_error:
            result["btc_error"] = f"Binance: {binance_error}; Coinbase: {coinbase_error}"
    try:
        if not result["source_btc"].startswith("Binance"):
            raise ValueError("Use Coinbase baseline with Coinbase spot")
        candles = fetch_json(f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=15m&startTime={window_start * 1000}&limit=1")
        if candles and int(candles[0][0]) == window_start * 1000:
            result["window_start_btc"] = float(candles[0][1])
    except Exception as binance_error:
        try:
            if not result["source_btc"].startswith("Coinbase"):
                raise ValueError("Matching exchange baseline unavailable; no cross-exchange comparison")
            url = ("https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=900"
                   f"&start={datetime.fromtimestamp(window_start, timezone.utc).isoformat()}"
                   f"&end={datetime.fromtimestamp(window_start + 900, timezone.utc).isoformat()}")
            candles = fetch_json(url)
            candle = next((row for row in candles if int(row[0]) == window_start), None)
            if candle is not None:
                result["window_start_btc"] = float(candle[3])
            else:
                raise ValueError("Exact window opening candle unavailable")
        except Exception as coinbase_error:
            baseline_error = f"Window baseline: Binance: {binance_error}; Coinbase: {coinbase_error}"
            result["btc_error"] = (result["btc_error"] + "; " if result["btc_error"] else "") + baseline_error
    try:
        market = fetch_market(now)
        result.update({"market_slug": market["slug"], "up": market["up"], "down": market["down"], "market_error": market["error"]})
        result['details'] = market['details']
    except Exception as e:
        result["market_error"] = str(e)
    with sqlite3.connect(DB) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, btc REAL, window_start_btc REAL,
            up REAL, down REAL, market_slug TEXT NOT NULL, source_btc TEXT NOT NULL,
            market_source TEXT NOT NULL, btc_error TEXT, market_error TEXT)""")
        if 'details_json' not in {r[1] for r in conn.execute('PRAGMA table_info(samples)')}:
            conn.execute('ALTER TABLE samples ADD COLUMN details_json TEXT')
        conn.execute("INSERT INTO samples(timestamp,btc,window_start_btc,up,down,market_slug,source_btc,market_source,btc_error,market_error) VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (result["timestamp"], result["btc"], result["window_start_btc"], result["up"], result["down"], result["market_slug"], result["source_btc"], result["market_source"], result["btc_error"], result["market_error"]))
        conn.execute('UPDATE samples SET details_json=? WHERE id=last_insert_rowid()', (json.dumps(result.get('details')),))
    return result


class Handler(BaseHTTPRequestHandler):
    def send_json(self, value, status=200):
        payload = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        route = urlparse(self.path).path
        if route == '/dashboard.js':
            body = (ROOT / 'dashboard.js').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/javascript; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if route in ('/api/past', '/api/market-history'):
            try:
                query = parse_qs(urlparse(self.path).query)
                start = int(query.get('start', [int(time.time()) // 900 * 900 - 900])[0])
                if start < 0 or start % 900:
                    raise ValueError('Start must be a 15-minute Unix boundary')
                return self.send_json(public_data.past(start) if route == '/api/past' else public_data.history(start))
            except Exception as e:
                return self.send_json({'error': str(e)}, 502)
        if route == "/api/sample":
            return self.send_json(take_sample())
        if route == "/api/history":
            with sqlite3.connect(DB) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute("SELECT * FROM samples ORDER BY id DESC LIMIT 1080").fetchall()
            values = [dict(row) for row in reversed(rows)]
            for row in values:
                row['details'] = json.loads(row.get('details_json') or 'null')
            return self.send_json(values)
        if route in ("/", "/index.html", "/backtest"):
            page = "backtest.html" if route == "/backtest" else "index.html"
            body = (ROOT / page).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        self.send_error(404)

    def log_message(self, fmt, *args):
        print(f"{self.log_date_time_string()} {fmt % args}")


if __name__ == "__main__":
    print(f"BTC Up or Down running at http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
