"""Public market data, with raw responses retained for provenance."""
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DB = Path(__file__).parent / 'samples.sqlite3'


def get(url):
    with urlopen(Request(url, headers={'User-Agent': 'BTCResearch/2', 'Cache-Control': 'no-cache'}), timeout=12) as response:
        raw = response.read().decode()
    with sqlite3.connect(DB, timeout=30) as db:
        db.execute('CREATE TABLE IF NOT EXISTS public_responses (id INTEGER PRIMARY KEY, received REAL, url TEXT, body TEXT)')
        db.execute('INSERT INTO public_responses(received,url,body) VALUES(?,?,?)', (time.time(), url, raw))
    return json.loads(raw)


def array(value):
    return json.loads(value) if isinstance(value, str) else (value or [])


def metadata(start):
    slug = f'btc-updown-15m-{start}'
    rows = get('https://gamma-api.polymarket.com/markets?' + urlencode({'slug': slug}))
    if not rows:
        rows = get('https://gamma-api.polymarket.com/markets?' + urlencode({'slug': slug, 'closed': 'true'}))
    if not rows:
        raise ValueError('Market unavailable: ' + slug)
    m = rows[0]
    event = next((e for e in m.get('events', []) if e.get('slug') == slug), {})
    details = event.get('eventMetadata') or {}
    outcomes = array(m.get('outcomes'))
    ids = array(m.get('positionIds') if m.get('version') == 'v2' else m.get('clobTokenIds'))
    prices = array(m.get('outcomePrices'))
    winner = None
    if m.get('closed') and (m.get('resolutionStatus') == 'resolved' or m.get('umaResolutionStatus') == 'resolved'):
        winner = next((o for o, p in zip(outcomes, prices) if float(p) == 1), None)
    return {'slug': slug, 'start': start, 'end': start + 900, 'question': m.get('question'),
            'price_to_beat': details.get('priceToBeat'), 'final_price': details.get('finalPrice'),
            'closed': m.get('closed'), 'winner': winner, 'rules': m.get('description'),
            'source': m.get('resolutionSource'), 'updated_at': m.get('updatedAt'),
            'ids': dict(zip(outcomes, ids)), 'fee_schedule': m.get('feeSchedule')}


def book(asset):
    data = get('https://clob.polymarket.com/book?' + urlencode({'token_id': asset}))
    bids = [float(x['price']) for x in data.get('bids', []) if float(x['size']) > 0]
    asks = [float(x['price']) for x in data.get('asks', []) if float(x['size']) > 0]
    return {'bid': max(bids, default=None), 'ask': min(asks, default=None),
            'timestamp': data.get('timestamp'), 'asset_id': asset, 'hash': data.get('hash')}


def live(start):
    m = metadata(start)
    m['books'] = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {side: pool.submit(book, asset) for side, asset in m['ids'].items()}
        for side, job in jobs.items():
            try:
                m['books'][side] = job.result()
            except Exception as e:
                m['books'][side] = {'ask': None, 'bid': None, 'error': str(e)}
    return m


def past(start, count=16):
    def one(t):
        try:
            return metadata(t)
        except Exception as e:
            return {'start': t, 'slug': f'btc-updown-15m-{t}', 'error': str(e)}
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one, [start - i * 900 for i in range(count)]))


def history(start):
    m = metadata(start)
    result = {'market': m, 'series': {}, 'errors': {}}
    for side, asset in m['ids'].items():
        params = {'token_id': asset, 'start': start, 'end': start + 901, 'bucket_seconds': 60}
        points = []
        seen = set()
        try:
            while True:
                data = get('https://data-api.polymarket.com/v2/prices-history?' + urlencode(params))
                points.extend(data.get('data', []))
                cursor = data.get('pagination', {}).get('next_cursor')
                if not cursor:
                    break
                if cursor in seen:
                    raise ValueError('Repeated pagination cursor')
                seen.add(cursor)
                params['cursor'] = cursor
            result['series'][side] = points
        except Exception as e:
            result['errors'][side] = str(e)
    return result
