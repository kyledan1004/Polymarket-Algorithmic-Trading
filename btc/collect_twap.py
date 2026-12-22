"""Record authenticated PolyBolt BTC TWAP messages locally; never sends orders."""
import json
import os
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "samples.sqlite3"


def load_credentials():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
    names = ("CHAINLINK_API_KEY", "POLYMARKET_API_KEY", "POLYMARKET_API_SECRET", "POLYMARKET_API_PASSPHRASE")
    if any(not os.environ.get(name) for name in names):
        raise SystemExit("Credentials missing. Fill the four fields from .env.example in a local .env file.")
    return {name: os.environ[name] for name in names}


def initialize(conn):
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS twap_messages (
        id INTEGER PRIMARY KEY, received_ms INTEGER NOT NULL,
        connection_started_ms INTEGER NOT NULL, payload TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS twap_points (
        id INTEGER PRIMARY KEY, message_id INTEGER NOT NULL,
        observed_ms INTEGER NOT NULL, received_ms INTEGER NOT NULL,
        price_decimal TEXT NOT NULL, symbol TEXT NOT NULL,
        source TEXT NOT NULL, window_seconds INTEGER NOT NULL,
        is_snapshot INTEGER NOT NULL, sequence INTEGER)""")
    conn.commit()


def record(conn, message, received, connection_started):
    if message.get("channel") != "price.crypto.twap":
        return 0
    payload = message.get("payload", {})
    if (payload.get("symbol") != "btcusd" or payload.get("source") != "chainlink"
            or payload.get("window_seconds") != 60):
        raise ValueError("Unexpected feed identity")
    snapshot = bool(message.get("snapshot"))
    points = payload.get("data", []) if snapshot else [payload]
    with conn:
        cursor = conn.execute("INSERT INTO twap_messages(received_ms,connection_started_ms,payload) VALUES(?,?,?)",
                              (received, connection_started, json.dumps(message)))
        for point in points:
            # Preserve decimal text; never reconstruct the target from rounded prices.
            value = point.get("full_accuracy_value")
            if value is None:
                raise ValueError("Exact decimal price missing")
            conn.execute("""INSERT INTO twap_points(message_id,observed_ms,received_ms,
                price_decimal,symbol,source,window_seconds,is_snapshot,sequence)
                VALUES(?,?,?,?,?,?,?,?,?)""", (cursor.lastrowid, int(point["timestamp"]),
                received, str(value), "btcusd", "chainlink", 60, int(snapshot), message.get("seq")))
    return len(points)


def main():
    credentials = load_credentials()
    try:
        import websocket
    except ImportError:
        raise SystemExit("Install the recorder dependency: py -m pip install -r requirements.txt")
    with sqlite3.connect(DB, timeout=30) as conn:
        initialize(conn)
        delay = 2
        while True:
            socket = None
            try:
                connection_started = int(time.time() * 1000)
                socket = websocket.create_connection("wss://ws-live-v2.polymarket.com/ws", timeout=30)
                socket.send(json.dumps({"op": "auth", "rid": "a1", "auth": {
                    "apiKey": credentials["POLYMARKET_API_KEY"],
                    "secret": credentials["POLYMARKET_API_SECRET"],
                    "passphrase": credentials["POLYMARKET_API_PASSPHRASE"]},
                    "chainlink_api_key": credentials["CHAINLINK_API_KEY"]}))
                authenticated = False
                while True:
                    raw = socket.recv()
                    if not raw:
                        raise ConnectionError("Socket closed")
                    message = json.loads(raw)
                    if message.get("op") == "error" or message.get("error"):
                        raise SystemExit("Provider rejected the request. Check API credentials and feed access locally.")
                    if message.get("op") == "authed":
                        authenticated = True
                        socket.send(json.dumps({"op": "subscribe", "rid": "s1", "subscriptions": [
                            {"channel": "price.crypto.twap", "filter": {
                                "symbol": "btcusd", "window_seconds": 60, "provider": "chainlink"}}]}))
                        print("Authenticated; subscribed to BTC/USD 60-second TWAP.", flush=True)
                    elif authenticated:
                        count = record(conn, message, int(time.time() * 1000), connection_started)
                        if count:
                            delay = 2
                            print(f"Saved {count} TWAP point(s).", flush=True)
            except KeyboardInterrupt:
                print("Recorder stopped; saved data remains in samples.sqlite3.")
                return
            except Exception as exc:
                # Never print provider payloads or exception text that could echo credentials.
                print(f"Feed interrupted ({type(exc).__name__}); reconnecting in {delay}s.", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 30)
            finally:
                if socket is not None:
                    socket.close()


if __name__ == "__main__":
    main()
