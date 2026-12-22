"""Download free daily BTC/USD candles and create a simple SVG price chart."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "data" / "btc_usd_daily.csv"
CHART_PATH = ROOT / "outputs" / "btc_usd_daily.svg"
API_URL = "https://api.exchange.coinbase.com/products/BTC-USD/candles"
GRANULARITY_SECONDS = 86_400  # one day
DAYS = 90


def fetch_candles() -> list[dict[str, float | int | str]]:
    """Fetch daily OHLCV candles. Coinbase returns [time, low, high, open, close, volume]."""
    # Stop at today's UTC midnight so the dataset contains completed daily candles only.
    end = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=DAYS)
    params = urlencode(
        {
            "granularity": GRANULARITY_SECONDS,
            "start": start.isoformat().replace("+00:00", "Z"),
            "end": end.isoformat().replace("+00:00", "Z"),
        }
    )
    request = Request(
        f"{API_URL}?{params}",
        headers={"User-Agent": "btc-research-learning-project/0.1", "Accept": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))

    rows = []
    for candle in payload:
        timestamp, low, high, open_price, close, volume = candle
        # Some market APIs include the candle starting exactly at `end`; it is still in progress.
        if timestamp >= int(end.timestamp()):
            continue
        rows.append(
            {
                "timestamp_utc": datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
                "timestamp_unix": int(timestamp),
                "open": float(open_price),
                "high": float(high),
                "low": float(low),
                "close": float(close),
                "volume_btc": float(volume),
            }
        )
    return sorted(rows, key=lambda row: int(row["timestamp_unix"]))


def write_csv(rows: list[dict[str, float | int | str]]) -> None:
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    fields = ["timestamp_utc", "timestamp_unix", "open", "high", "low", "close", "volume_btc"]
    with CSV_PATH.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_chart(rows: list[dict[str, float | int | str]]) -> None:
    """Write a dependency-free SVG close-price chart."""
    width, height = 1000, 560
    left, right, top, bottom = 92, 28, 48, 76
    plot_w, plot_h = width - left - right, height - top - bottom
    prices = [float(row["close"]) for row in rows]
    low, high = min(prices), max(prices)
    pad = (high - low) * 0.08 or max(high * 0.01, 1)
    low -= pad
    high += pad

    def x_at(index: int) -> float:
        return left + (index / max(len(rows) - 1, 1)) * plot_w

    def y_at(price: float) -> float:
        return top + (high - price) / (high - low) * plot_h

    points = " ".join(f"{x_at(i):.1f},{y_at(price):.1f}" for i, price in enumerate(prices))
    grid = []
    for fraction in range(5):
        y = top + fraction * plot_h / 4
        value = high - fraction * (high - low) / 4
        grid.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#dbe3ef" />'
            f'<text x="{left-12}" y="{y+5:.1f}" text-anchor="end" class="axis">${value:,.0f}</text>'
        )

    first_date = str(rows[0]["timestamp_utc"])[:10]
    last_date = str(rows[-1]["timestamp_utc"])[:10]
    chart = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<style>text{{font-family:Segoe UI,Arial,sans-serif;fill:#172033}}.axis{{font-size:13px;fill:#64748b}}.title{{font-size:22px;font-weight:700}}.sub{{font-size:13px;fill:#64748b}}</style>
<rect width="100%" height="100%" fill="#ffffff" />
<text x="{left}" y="28" class="title">Bitcoin (BTC/USD) daily close</text>
<text x="{left}" y="45" class="sub">Coinbase Exchange public market data · {first_date} to {last_date} UTC</text>
{''.join(grid)}
<polyline points="{points}" fill="none" stroke="#2563eb" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" />
<text x="{left}" y="{height-30}" class="axis">{first_date}</text>
<text x="{width-right}" y="{height-30}" text-anchor="end" class="axis">{last_date}</text>
<text x="24" y="{top+plot_h/2}" transform="rotate(-90 24 {top+plot_h/2})" text-anchor="middle" class="axis">Price (USD)</text>
</svg>'''
    CHART_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHART_PATH.write_text(chart, encoding="utf-8")


def main() -> None:
    rows = fetch_candles()
    if not rows:
        raise RuntimeError("The API returned no candles. Try again or inspect the API response.")
    write_csv(rows)
    write_chart(rows)
    print(f"Downloaded {len(rows)} daily candles.")
    print(f"CSV:   {CSV_PATH}")
    print(f"Chart: {CHART_PATH}")
    print(f"Range: {rows[0]['timestamp_utc']} through {rows[-1]['timestamp_utc']}")
    print(f"Latest close: ${float(rows[-1]['close']):,.2f}")


if __name__ == "__main__":
    main()
