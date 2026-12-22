"""Local collection and conservative paper execution. Never submits orders."""
import copy
import hashlib
import json
import threading
import time
from . import providers, research, store


def account(asset, config, db=None):
    if db is None:
        with store.connect() as connection:
            return account(asset, config, connection)
    rows = db.execute('SELECT cost,status,pnl FROM paper_trades WHERE asset=?', (asset,)).fetchall()
    realized = sum(r['pnl'] or 0 for r in rows if r['status'] == 'settled')
    reserved = sum(r['cost'] for r in rows if r['status'] == 'open')
    equity = config['initial_bankroll_per_asset'] + realized
    return {'initial': config['initial_bankroll_per_asset'], 'realized_pnl': realized,
            'reserved_cost': reserved, 'cash': equity-reserved,
            'equity_at_cost': equity, 'trades': len(rows)}


def book_before(books, side, when, max_age):
    eligible = [b for b in books if b['side'] == side and b.get('observed') is not None
                and b['received'] <= when and b['observed'] <= when
                and 0 <= when-b['observed'] <= max_age and b.get('mid') is not None]
    return max(eligible, key=lambda b: b['received'], default=None)


def live_feature(m, books, decision, config):
    age = config['live_book_max_age_seconds']
    up = book_before(books, 'Up', decision, age)
    down = book_before(books, 'Down', decision, age)
    early = book_before(books, 'Up', decision-180, age)
    if not all((up, down, early)):
        return None, ['missing_fresh_locally_captured_history']
    if abs(up['mid']+down['mid']-1) > .15:
        return None, ['inconsistent_outcome_quotes']
    row = {'slug': m['slug'], 'asset': m['asset'], 'start': m['start'], 'end': m['end'],
           'decision': decision, 'p': up['mid']/(up['mid']+down['mid']),
           'drift': up['mid']-early['mid'], 'path': [],
           'raw_ids': [b['raw_id'] for b in (up, down, early)],
           'input_timestamps': [b['observed'] for b in (up, down, early)],
           'availability_timestamps': [b['received'] for b in (up, down, early)],
           'data_mode': 'prospective_local_order_book_midpoints'}
    return row, []


def attempt_trade(m, decision, prediction, execution_books, config, risk_flags, now=None):
    now = time.time() if now is None else now
    reasons = list(risk_flags) + list(m['flags'])
    if m['asset'] == 'natgas' and not m.get('roll_verified'):
        reasons.append('futures_contract_month_unverified')
    if not decision <= now <= decision+config['decision_grace_seconds']:
        reasons.append('outside_fixed_entry_grace')
    if now >= m['end'] or m['closed']:
        reasons.append('market_closed')
    if m.get('accepting_orders') is not True:
        reasons.append('market_not_confirmed_accepting_orders')
    if m['opening'] is None:
        reasons.append('opening_reference_missing')
    if m['received'] > decision:
        reasons.append('market_metadata_not_captured_before_decision')
    for side in ('Up', 'Down'):
        b = execution_books.get(side)
        if not b or b['observed'] is None or not b['observed'] <= b['received'] <= now \
                or now-b['observed'] > config['live_book_max_age_seconds']:
            reasons.append(side.lower()+'_book_stale_or_unavailable')
        elif b['spread'] is None or not 0 <= b['spread'] <= config['max_spread']:
            reasons.append(side.lower()+'_spread_invalid_or_too_wide')
    if reasons:
        return {'status': 'no_bet', 'reasons': sorted(set(reasons))}
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM paper_trades WHERE slug=?', (m['slug'],)).fetchone():
            return {'status': 'already_recorded'}
        wallet = account(m['asset'], config, db)
        offers = []
        p = prediction['probabilities']['ensemble']
        for side, prob in (('Up', p), ('Down', 1-p)):
            b = execution_books[side]
            sizing = research.size_bet(prob, b['ask'], max(0, wallet['cash']), config,
                                      m['fee_schedule'], m['fees_enabled'], b['ask_size'])
            if sizing['stake'] > 0 and sizing['shares'] >= b['min_size']:
                offers.append((side, sizing))
        if not offers:
            return {'status': 'no_bet', 'reasons': ['no_eligible_cost_adjusted_edge_or_minimum_size']}
        side, sizing = max(offers, key=lambda offer: offer[1]['edge'])
        payload = {'sizing': sizing, 'prediction': prediction, 'signal_decision': decision,
                   'execution_books': execution_books, 'metadata_raw_id': m['raw_id'],
                   'mode': 'simulated_buy_at_observed_ask_plus_slippage', 'asset': m['asset'],
                   'limitation': 'Paper fill assumes observed depth remains available; no real order was submitted.'}
        db.execute('''INSERT INTO paper_trades(slug,asset,opened,side,shares,cost,status,payload)
                      VALUES(?,?,?,?,?,?,?,?)''', (m['slug'], m['asset'], now, side,
                      sizing['shares'], sizing['stake'], 'open', json.dumps(payload)))
    return {'status': 'paper_opened', 'side': side, **sizing}


def settle(m):
    if not m.get('payouts'):
        return False
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT * FROM paper_trades WHERE slug=? AND status='open'", (m['slug'],)).fetchone()
        if not row:
            return False
        payout = row['shares'] * m['payouts'][row['side']]
        payload = json.loads(row['payload'])
        payload['settlement'] = {'raw_id': m['raw_id'], 'received': m['received'],
                                 'payout_per_share': m['payouts'][row['side']]}
        db.execute("UPDATE paper_trades SET status='settled',payout=?,pnl=?,payload=? WHERE id=?",
                   (payout, payout-row['cost'], json.dumps(payload), row['id']))
    return True


class Engine:
    def __init__(self, config):
        self.config = config
        self.lock = threading.RLock()
        self.heartbeat_at = 0
        self.active = False
        self.stopping = threading.Event()
        self.current = {}
        self.last_discussed = {}
        self.processed = set()
        self.report, self.models = research.latest()
        self.last_settlement = 0
        self.job = {'running': False, 'message': 'Ready'}

    def heartbeat(self, active):
        with self.lock:
            self.active = bool(active)
            self.heartbeat_at = time.time()

    def snapshot(self):
        with self.lock:
            collecting = self.active and time.time()-self.heartbeat_at < 20
            current, job = copy.deepcopy(self.current), dict(self.job)
        return {'collecting': collecting, 'current': current, 'job': job,
                'counts': store.counts(), 'discussions': store.latest_discussions(),
                'paper': store.paper_rows(), 'accounts': {a: account(a, self.config) for a in self.config['assets']},
                'config': self.config, 'assets': providers.ASSETS, 'server_time': time.time()}

    def start_job(self, name):
        if name not in ('backfill', 'backtest'):
            raise ValueError('Unknown job')
        with self.lock:
            if self.job['running']:
                return False
            self.job = {'running': True, 'name': name, 'started': time.time(), 'message': 'Starting '+name}
        def progress(message):
            with self.lock:
                self.job['message'] = message
        def work():
            try:
                if name == 'backfill':
                    result = providers.backfill(self.config, progress)
                    (store.ROOT/'reports'/'backfill.json').write_text(json.dumps(result, indent=2))
                    progress('Backfill finished; '+str(len(result['errors']))+' data errors recorded')
                else:
                    report, models = research.run(self.config, progress)
                    with self.lock:
                        self.report, self.models = report, models
                    progress('Chronological evaluation finished')
            except Exception as exc:
                progress(type(exc).__name__+': '+str(exc))
            finally:
                with self.lock:
                    self.job['running'] = False
                    self.job['finished'] = time.time()
        threading.Thread(target=work, daemon=True).start()
        return True

    def discuss(self, m, books, now):
        asset = m['asset']
        fixed = m['start']+self.config['decision_offset_seconds']
        paper_due = fixed <= now <= fixed+self.config['decision_grace_seconds'] and m['slug'] not in self.processed
        if not paper_due and now-self.last_discussed.get(asset, 0) < 30:
            return
        self.last_discussed[asset] = now
        decision = fixed if paper_due else now
        row, reasons = live_feature(m, books, decision, self.config)
        model = self.models.get(asset)
        if not model:
            reasons.append('no_validated_model_yet')
        elif model['built_at'] > decision:
            reasons.append('model_built_after_decision')
        elif model['config_sha256'] != hashlib.sha256(json.dumps(self.config, sort_keys=True).encode()).hexdigest():
            reasons.append('model_configuration_mismatch')
        if row and model:
            pred = research.forecast(model, row)
            transcript = research.discussion(model, row, pred, reasons)
        else:
            pred = None
            transcript = {'slug': m['slug'], 'asset': asset, 'decision': decision,
                          'data_mode': 'prospective_local_order_book_midpoints', 'risk_flags': reasons,
                          'messages': [{'role': 'risk reviewer', 'text': 'Waiting: '+', '.join(reasons)}]}
        transcript['entry_decision'] = paper_due
        transcript['paper'] = {'status': 'observation_only', 'reasons': ['paper_entry_only_at_five_minutes']}
        if paper_due:
            self.processed.add(m['slug'])
            if pred:
                execution = {side: next((b for b in reversed(books) if b['side'] == side), None) for side in ('Up','Down')}
                transcript['paper'] = attempt_trade(m, fixed, pred, execution, self.config, transcript['risk_flags'], now)
            else:
                transcript['paper'] = {'status': 'no_bet', 'reasons': reasons}
        store.discussion(m['slug'], asset, decision, transcript)

    def tick(self):
        for asset in self.config['assets']:
            now = time.time()
            start = int(now)//900*900
            with self.lock:
                previous = self.current.get(asset, {})
            m = previous.get('market')
            try:
                fixed = start+self.config['decision_offset_seconds']
                preserve_entry_metadata = m and m['start'] == start and m['received'] <= fixed \
                    and fixed <= now <= fixed+self.config['decision_grace_seconds']
                if not m or m['start'] != start or (now-m['received'] > 60 and not preserve_entry_metadata):
                    m = providers.market(asset, start)
                quotes = {side: providers.order_book(m, side) for side in ('Up', 'Down')}
                books = store.books(m['slug'])
                self.discuss(m, books, time.time())
                value = {'market': m, 'books': quotes, 'sampled': time.time(), 'error': None,
                         'chart': [{'t': b['received'], 'side': b['side'], 'mid': b['mid']} for b in books[-720:]]}
            except Exception as exc:
                value = {**previous, 'error': type(exc).__name__+': '+str(exc), 'attempted': time.time()}
            with self.lock:
                self.current[asset] = value
        if time.time()-self.last_settlement > 60:
            self.last_settlement = time.time()
            pending = {}
            for row in store.paper_rows():
                if row['status'] == 'open':
                    start = int(row['slug'].rsplit('-', 1)[1])
                    if start+900 <= time.time():
                        pending[row['slug']] = (row['asset'],start)
            # Resolve captured windows even when the decision was no bet.
            for m in reversed(store.markets()):
                if not m.get('payouts') and time.time()-7*86400 < m['end'] <= time.time():
                    pending.setdefault(m['slug'],(m['asset'],m['start']))
                if len(pending) >= 12:
                    break
            for asset,start in pending.values():
                try:
                    settle(providers.market(asset,start))
                except Exception:
                    pass  # Keep unsettled positions reserved and retry next poll.

    def loop(self):
        while not self.stopping.is_set():
            with self.lock:
                enabled = self.active and time.time()-self.heartbeat_at < 20
            started = time.monotonic()
            if enabled:
                try:
                    self.tick()
                except Exception as exc:
                    with self.lock:
                        self.current['collector_error'] = str(exc)
            self.stopping.wait(max(.1, self.config['sample_seconds']-(time.monotonic()-started)))

    def start(self):
        threading.Thread(target=self.loop, daemon=True, name='public-market-collector').start()
