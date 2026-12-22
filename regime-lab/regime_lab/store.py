import hashlib
import json
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / 'data' / 'research.sqlite3'


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=30, factory=ClosingConnection)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    with connect() as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.executescript('''
          CREATE TABLE IF NOT EXISTS raw_responses (
            id INTEGER PRIMARY KEY, received REAL NOT NULL, url TEXT NOT NULL,
            sha256 TEXT NOT NULL, body TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS markets (
            slug TEXT PRIMARY KEY, asset TEXT NOT NULL, start INTEGER NOT NULL,
            end INTEGER NOT NULL, received REAL NOT NULL, raw_id INTEGER, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS price_points (
            slug TEXT NOT NULL, side TEXT NOT NULL, observed INTEGER NOT NULL,
            resolution INTEGER NOT NULL, price REAL NOT NULL, received REAL NOT NULL,
            raw_id INTEGER NOT NULL, PRIMARY KEY(slug,side,observed,resolution));
          CREATE TABLE IF NOT EXISTS book_snapshots (
            id INTEGER PRIMARY KEY, slug TEXT NOT NULL, side TEXT NOT NULL,
            observed REAL, received REAL NOT NULL, raw_id INTEGER NOT NULL, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS discussions (
            id INTEGER PRIMARY KEY, slug TEXT NOT NULL, asset TEXT NOT NULL,
            decision REAL NOT NULL, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS history_imports (
            slug TEXT NOT NULL, side TEXT NOT NULL, finished REAL NOT NULL,
            points INTEGER NOT NULL, PRIMARY KEY(slug,side));
          CREATE TABLE IF NOT EXISTS paper_trades (
            id INTEGER PRIMARY KEY, slug TEXT UNIQUE NOT NULL, asset TEXT NOT NULL,
            opened REAL NOT NULL, side TEXT NOT NULL, shares REAL NOT NULL,
            cost REAL NOT NULL, status TEXT NOT NULL, payout REAL, pnl REAL,
            payload TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS prices_market_time ON price_points(slug,observed);
          CREATE INDEX IF NOT EXISTS books_market_time ON book_snapshots(slug,received);
        ''')


def archive(url, body):
    received = time.time()
    with connect() as db:
        cursor = db.execute('INSERT INTO raw_responses(received,url,sha256,body) VALUES(?,?,?,?)',
                            (received, url, hashlib.sha256(body.encode()).hexdigest(), body))
        return cursor.lastrowid, received


def save_market(m):
    with connect() as db:
        db.execute('''INSERT INTO markets VALUES(?,?,?,?,?,?,?) ON CONFLICT(slug) DO UPDATE SET
          received=excluded.received,raw_id=excluded.raw_id,payload=excluded.payload''',
                   (m['slug'], m['asset'], m['start'], m['end'], m['received'], m['raw_id'], json.dumps(m)))


def markets(asset=None):
    with connect() as db:
        sql = 'SELECT payload FROM markets'
        args = ()
        if asset:
            sql += ' WHERE asset=?'
            args = (asset,)
        return [json.loads(r[0]) for r in db.execute(sql + ' ORDER BY start', args)]


def get_market(slug):
    with connect() as db:
        row = db.execute('SELECT payload FROM markets WHERE slug=?', (slug,)).fetchone()
        return json.loads(row[0]) if row else None


def save_points(slug, side, points, raw_id, received):
    with connect() as db:
        for p in points:
            t, price, resolution = int(p['timestamp']), float(p['price']), int(p['resolution_seconds'])
            if not 0 <= price <= 1 or resolution < 0:
                raise ValueError('Invalid historical price')
            db.execute('INSERT OR IGNORE INTO price_points VALUES(?,?,?,?,?,?,?)',
                       (slug, side, t, resolution, price, received, raw_id))


def points(slug, side='Up'):
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT * FROM price_points WHERE slug=? AND side=? ORDER BY observed', (slug, side))]


def save_book(slug, side, payload):
    with connect() as db:
        db.execute('INSERT INTO book_snapshots(slug,side,observed,received,raw_id,payload) VALUES(?,?,?,?,?,?)',
                   (slug, side, payload['observed'], payload['received'], payload['raw_id'], json.dumps(payload)))


def books(slug):
    with connect() as db:
        return [json.loads(r[0]) for r in db.execute('SELECT payload FROM book_snapshots WHERE slug=? ORDER BY received', (slug,))]


def discussion(slug, asset, decision, payload):
    with connect() as db:
        db.execute('INSERT INTO discussions(slug,asset,decision,payload) VALUES(?,?,?,?)',
                   (slug, asset, decision, json.dumps(payload)))


def latest_discussions(limit=20):
    with connect() as db:
        return [json.loads(r[0]) for r in db.execute('SELECT payload FROM discussions ORDER BY id DESC LIMIT ?', (limit,))]


def paper_rows():
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT * FROM paper_trades ORDER BY opened DESC')]


def counts():
    with connect() as db:
        return {name: db.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0]
                for name in ('markets', 'price_points', 'book_snapshots', 'discussions', 'paper_trades', 'raw_responses')}
