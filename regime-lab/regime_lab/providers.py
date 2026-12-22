import hashlib
import gzip
import json
import math
import threading
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from . import store

ASSETS = {
 'japan225': {'name': 'Japan 225', 'unit': 'index points', 'series': '13232',
              'source': 'https://data.chain.link/streams/225.jp-jpy-equityprice-streams'},
 'natgas': {'name': 'Natural gas', 'unit': 'USD', 'series': '13051',
            'source': 'https://data.chain.link/streams/natgas-usd-futuresprice-streams'}
}
_rate_lock = threading.Lock()
_next_request = 0.0


def epoch(value):
    if isinstance(value, (int, float)):
        return int(value)
    return int(datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp())


def array(value):
    return json.loads(value) if isinstance(value, str) else (value or [])


def get(url):
    global _next_request
    if not url.startswith(('https://gamma-api.polymarket.com/', 'https://clob.polymarket.com/',
                           'https://data-api.polymarket.com/', 'https://api.dataengine.chain.link/api/v1/discovery')):
        raise ValueError('Only approved public data endpoints are allowed')
    for attempt in range(3):
        with _rate_lock:
            time.sleep(max(0, _next_request - time.monotonic()))
            _next_request = time.monotonic() + .14
        try:
            with urlopen(Request(url, headers={'User-Agent': 'RegimeResearch/0.1', 'Accept': 'application/json', 'Accept-Encoding': 'gzip'}), timeout=12) as r:
                body_bytes = r.read()
                if r.headers.get('Content-Encoding') == 'gzip':
                    body_bytes = gzip.decompress(body_bytes)
                body = body_bytes.decode('utf-8')
            raw_id, received = store.archive(url, body)
            return json.loads(body), raw_id, received
        except HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            time.sleep(min(10, 2 ** attempt))
    raise RuntimeError('Request retries exhausted')


def normalize(m, event, asset, raw_id, received):
    slug = m['slug']
    if not slug.startswith(asset + '-updown-15m-'):
        raise ValueError('Wrong market family')
    start = int(slug.rsplit('-', 1)[1])
    end = epoch(m['endDate'])
    supplied_start = m.get('eventStartTime') or event.get('startTime')
    flags = []
    if end - start != 900 or (supplied_start and epoch(supplied_start) != start):
        flags.append('window_mismatch')
    outcomes = array(m.get('outcomes'))
    ids = array(m.get('positionIds') if m.get('version') == 'v2' else m.get('clobTokenIds'))
    tokens = dict(zip(outcomes, ids))
    if set(tokens) != {'Up', 'Down'}:
        flags.append('outcome_mapping_missing')
    details = event.get('eventMetadata') or {}
    opening, final = details.get('priceToBeat'), details.get('finalPrice')
    source = m.get('resolutionSource')
    rules = m.get('description') or ''
    if source != ASSETS[asset]['source'] or 'greater than or equal' not in rules:
        flags.append('unverified_rules')
    payouts = None
    if m.get('closed') and (m.get('resolutionStatus') == 'resolved' or m.get('umaResolutionStatus') == 'resolved'):
        prices = array(m.get('outcomePrices'))
        if len(prices) == 2:
            payouts = {side: float(p) for side, p in zip(outcomes, prices)}
    outcome = None
    if payouts and payouts.get('Up') in (0., 1.) and payouts.get('Down') == 1 - payouts['Up']:
        outcome = int(payouts['Up'])
    elif payouts:
        flags.append('split_or_void_resolution')
    if outcome is not None and opening is not None and final is not None:
        if outcome != int(float(final) >= float(opening)):
            flags.append('boundary_outcome_mismatch_or_fallback')
    if opening is None:
        flags.append('opening_reference_missing')
    return {'slug': slug, 'asset': asset, 'question': m.get('question'), 'start': start, 'end': end,
            'tokens': tokens, 'opening': opening, 'final': final, 'outcome': outcome, 'payouts': payouts,
            'closed': bool(m.get('closed')), 'resolution_status': m.get('resolutionStatus') or m.get('umaResolutionStatus'),
            'accepting_orders': m.get('acceptingOrders'),
            'resolved_at': epoch(m['closedTime']) if payouts and m.get('closedTime') else received if payouts else None,
            'rules': rules, 'rule_hash': hashlib.sha256(rules.encode()).hexdigest(), 'source': source,
            'reference_kind': 'Polymarket-published Chainlink boundary value; not a raw Chainlink report',
            'reference_observation_status': 'raw observation timestamps and market status unavailable',
            'contract_month': None, 'expiry': None, 'roll_verified': False if asset == 'natgas' else None,
            'fee_schedule': m.get('feeSchedule'), 'fees_enabled': m.get('feesEnabled'),
            'flags': flags, 'received': received, 'raw_id': raw_id, 'version': m.get('version')}


def market(asset, start):
    slug = f'{asset}-updown-15m-{start}'
    for extra in ({}, {'closed': 'true'}):
        rows, raw_id, received = get('https://gamma-api.polymarket.com/markets?' + urlencode({'slug': slug, **extra}))
        if rows:
            m = rows[0]
            event = next((e for e in m.get('events', []) if e.get('slug') == slug), {})
            normalized = normalize(m, event, asset, raw_id, received)
            store.save_market(normalized)
            return normalized
    raise LookupError('No market in this window (session gap or not listed)')


def discover(asset, cutoff, limit):
    found = []
    for offset in range(0, limit, 100):
        rows, raw_id, received = get('https://gamma-api.polymarket.com/events?' + urlencode({
            'series_id': ASSETS[asset]['series'], 'closed': 'true', 'limit': min(100, limit-offset),
            'offset': offset, 'order': 'startTime', 'ascending': 'false'}))
        if not rows:
            break
        oldest = math.inf
        for event in rows:
            for m in event.get('markets', []):
                if not m.get('slug', '').startswith(asset+'-updown-15m-'):
                    continue
                item = normalize(m, event, asset, raw_id, received)
                oldest = min(oldest, item['start'])
                if item['start'] >= cutoff:
                    store.save_market(item)
                    found.append(item)
        if oldest < cutoff or len(rows) < min(100, limit-offset):
            break
    return sorted({m['slug']: m for m in found}.values(), key=lambda m: m['start'])


def history(m, side):
    params = {'token_id': m['tokens'][side], 'start': m['start'], 'end': m['end']+1, 'bucket_seconds': 60}
    count, seen = 0, set()
    for _ in range(20):
        page, raw_id, received = get('https://data-api.polymarket.com/v2/prices-history?' + urlencode(params))
        points = page.get('data', [])
        store.save_points(m['slug'], side, points, raw_id, received)
        count += len(points)
        cursor = page.get('pagination', {}).get('next_cursor')
        if not cursor:
            with store.connect() as db:
                db.execute('INSERT OR REPLACE INTO history_imports VALUES(?,?,?,?)',
                           (m['slug'], side, time.time(), count))
            return count
        if cursor in seen:
            raise ValueError('History cursor repeated')
        seen.add(cursor)
        params['cursor'] = cursor
    raise ValueError('History page limit reached; partial response retained')


def order_book(m, side):
    asset_id = m['tokens'][side]
    b, raw_id, received = get('https://clob.polymarket.com/book?' + urlencode({'token_id': asset_id}))
    def levels(key):
        return [{'price': float(x['price']), 'size': float(x['size'])} for x in b.get(key, [])
                if 0 < float(x['price']) < 1 and float(x['size']) > 0]
    bids, asks = levels('bids'), levels('asks')
    bid = max((x['price'] for x in bids), default=None)
    ask = min((x['price'] for x in asks), default=None)
    result = {'slug': m['slug'], 'side': side, 'asset_id': asset_id,
              'bid': bid, 'ask': ask, 'ask_size': sum(x['size'] for x in asks if x['price'] == ask),
              'mid': (bid+ask)/2 if bid is not None and ask is not None and bid <= ask else None,
              'spread': ask-bid if bid is not None and ask is not None else None,
              'min_size': float(b.get('min_order_size', 0)), 'observed': float(b['timestamp'])/1000 if b.get('timestamp') else None,
              'received': received, 'raw_id': raw_id, 'hash': b.get('hash')}
    store.save_book(m['slug'], side, result)
    return result


def backfill(config, progress):
    started = time.monotonic()
    cutoff = int(time.time())-min(14, config['backfill_days'])*86400
    summary = {'assets': {}, 'errors': [], 'started': time.time()}
    for asset in config['assets']:
        progress(f'Discovering completed {asset} windows')
        try:
            found = discover(asset, cutoff, config['max_markets_per_asset'])
        except Exception as e:
            summary['errors'].append({'asset': asset, 'error': str(e)})
            continue
        npoints = 0
        for i, m in enumerate(found):
            if time.monotonic()-started > config['job_timeout_seconds']:
                summary['errors'].append('Runtime cap reached; collected data retained')
                return summary
            for side in ('Up', 'Down'):
                # Only fully paginated imports can be reused. Partial pages remain retryable.
                with store.connect() as db:
                    complete = db.execute('SELECT points FROM history_imports WHERE slug=? AND side=?',
                                          (m['slug'], side)).fetchone()
                if complete and complete['points'] > 0:
                    continue
                try:
                    npoints += history(m, side)
                except Exception as e:
                    summary['errors'].append({'slug': m['slug'], 'side': side, 'error': str(e)})
            if i % 10 == 0:
                progress(f'{asset}: history {i+1}/{len(found)}')
        summary['assets'][asset] = {'markets': len(found), 'new_points': npoints}
    summary['finished'] = time.time()
    return summary
