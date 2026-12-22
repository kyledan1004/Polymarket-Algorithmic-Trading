"""Deterministic experts and time-ordered evaluation. No LLM supplies probabilities."""
import hashlib
import json
import math
import random
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from . import store

MODEL_VERSION = 'odds-experts-v1'
STATES = ('bearish', 'neutral', 'bullish')
EXPERTS = ('trend', 'reversion', 'markov')


def clamp(p):
    return min(.99, max(.01, float(p)))


def state(p):
    return 0 if p < .45 else 2 if p > .55 else 1


def regime(p):
    return STATES[state(p)]


def at_or_before(points, when, max_age):
    # Historical buckets have no receipt time from the original session.
    # Conservatively wait until timestamp + bucket duration before using one.
    candidates = [p for p in points if p['resolution'] > 0
                  and p['observed'] + p['resolution'] <= when
                  and when-p['observed'] <= max_age]
    return max(candidates, key=lambda p: p['observed'], default=None)


def feature(m, up_points, down_points, config):
    decision = m['start'] + config['decision_offset_seconds']
    cutoff = decision - 180
    up = at_or_before(up_points, decision, config['quote_max_age_seconds'])
    down = at_or_before(down_points, decision, config['quote_max_age_seconds'])
    early = at_or_before(up_points, cutoff, config['quote_max_age_seconds'])
    if not up or not down or not early:
        return None, 'missing_or_stale_entry_history'
    if min(up['observed'], down['observed'], early['observed']) < m['start']:
        return None, 'history_outside_window'
    if not 0 < up['price'] < 1 or not 0 < down['price'] < 1:
        return None, 'terminal_or_extreme_quote'
    if abs(up['price'] + down['price'] - 1) > .15:
        return None, 'inconsistent_outcome_quotes'
    fatal = set(m['flags']) - {'opening_reference_missing'}
    if fatal:
        return None, ','.join(sorted(fatal))
    p = up['price'] / (up['price'] + down['price'])
    # The path is used for transition fitting only on completed training markets.
    path = [{'t': p0['observed'], 'p': p0['price']} for p0 in up_points
            if p0['resolution'] == 60 and m['start'] <= p0['observed']
            and p0['observed']+p0['resolution'] < m['end']]
    return {'slug': m['slug'], 'asset': m['asset'], 'start': m['start'], 'end': m['end'],
            'decision': decision, 'p': p, 'drift': up['price']-early['price'],
            'up_price': up['price'], 'down_price': down['price'], 'path': path,
            'y': m['outcome'], 'resolved_at': m.get('resolved_at') or m['received'],
            'fee_schedule': m.get('fee_schedule'), 'fees_enabled': m.get('fees_enabled'),
            'raw_ids': sorted({m['raw_id'], up['raw_id'], down['raw_id'], early['raw_id']}),
            'input_timestamps': [up['observed'], down['observed'], early['observed']],
            'availability_timestamps': [p0['observed']+p0['resolution'] for p0 in (up,down,early)],
            'data_mode': 'historical_reconstruction',
            'price_type': 'historical_price_observation_not_executable_ask'}, None


def dataset(asset, config):
    rows, exclusions = [], Counter()
    for m in store.markets(asset):
        if m['outcome'] not in (0, 1):
            exclusions['unresolved_or_split'] += 1
            continue
        row, reason = feature(m, store.points(m['slug']), store.points(m['slug'], 'Down'), config)
        if row:
            rows.append(row)
        else:
            exclusions[reason] += 1
    return sorted(rows, key=lambda x:x['decision']), dict(exclusions)


def raw_expert(name, row):
    if name == 'trend':
        return clamp(row['p'] + .5*row['drift'])
    if name == 'reversion':
        return clamp(row['p'] - .5*row['drift'])
    raise ValueError('Unknown expert')


def fit(train):
    if not train:
        raise ValueError('Empty training set')
    frequency = (sum(x['y'] for x in train)+1)/(len(train)+2)
    calibrators = {}
    for name in ('trend', 'reversion'):
        bins = [[0, 0, 0.] for _ in range(10)]
        for row in train:
            raw = raw_expert(name, row)
            b = bins[min(9, int(raw*10))]
            b[0] += 1
            b[1] += row['y']
            b[2] += raw
        calibrators[name] = bins
    counts = [[1. for _ in STATES] for _ in STATES]
    terminal = [[4., 4.*frequency] for _ in STATES]
    for row in train:
        path = row['path']
        for first, second in zip(path, path[1:]):
            if 0 < second['t']-first['t'] <= 90:
                counts[state(first['p'])][state(second['p'])] += 1
        if path:
            terminal[state(path[-1]['p'])][0] += 1
            terminal[state(path[-1]['p'])][1] += row['y']
    matrix = [[c/sum(r) for c in r] for r in counts]
    return {'version': MODEL_VERSION, 'frequency': frequency, 'calibrators': calibrators,
            'matrix': matrix, 'transition_counts': counts, 'terminal_up': [s/n for n,s in terminal],
            'train_n': len(train), 'training_latest_resolution': max(x['resolved_at'] for x in train),
            'training_slugs': [x['slug'] for x in train], 'weights': {name:1/3 for name in EXPERTS}}


def forecast(model, row):
    outputs = {}
    support = {}
    for name in ('trend', 'reversion'):
        raw = raw_expert(name, row)
        n, wins, total = model['calibrators'][name][min(9, int(raw*10))]
        # Eight pseudo-observations shrink sparse calibration bins toward their raw forecast.
        outputs[name] = clamp((wins + 8*raw)/(n+8))
        support[name] = n
    distribution = [float(i == state(row['p'])) for i in range(3)]
    steps = max(1, math.ceil((row['end']-row['decision'])/60))
    for _ in range(steps):
        distribution = [sum(distribution[i]*model['matrix'][i][j] for i in range(3)) for j in range(3)]
    outputs['markov'] = clamp(sum(distribution[i]*model['terminal_up'][i] for i in range(3)))
    outputs['ensemble'] = sum(model['weights'][name]*outputs[name] for name in EXPERTS)
    outputs['market'] = clamp(row['p'])
    outputs['frequency'] = model['frequency']
    outputs['coin_flip'] = .5
    return {'probabilities': outputs, 'regime': regime(outputs['ensemble']),
            'regime_basis': 'probability of this contract resolving Up; not a spot-price trend label',
            'disagreement': max(outputs[n] for n in EXPERTS)-min(outputs[n] for n in EXPERTS),
            'terminal_regime_probabilities': dict(zip(STATES, distribution)), 'support': support}


def calibrate_weights(model, validation):
    losses = {name:statistics.mean((forecast(model,r)['probabilities'][name]-r['y'])**2 for r in validation) for name in EXPERTS}
    raw = {name:math.exp(-10*losses[name]) for name in EXPERTS}
    model['weights'] = {name:v/sum(raw.values()) for name,v in raw.items()}
    model['validation_brier'] = losses
    model['validation_n'] = len(validation)
    model['fit_cutoff'] = max(x['resolved_at'] for x in validation)
    return model


def metrics(predictions, labels):
    if not labels:
        return {'n':0}
    ps = [clamp(p) for p in predictions]
    bins = []
    for lo in range(10):
        idx = [i for i,p in enumerate(ps) if lo/10 <= p < (lo+1)/10]
        if idx:
            bins.append({'bin':lo, 'n':len(idx), 'predicted':statistics.mean(ps[i] for i in idx),
                         'observed':statistics.mean(labels[i] for i in idx)})
    return {'n':len(ps), 'brier':statistics.mean((p-y)**2 for p,y in zip(ps,labels)),
            'log_loss':-statistics.mean(y*math.log(p)+(1-y)*math.log(1-p) for p,y in zip(ps,labels)),
            'accuracy':statistics.mean(int(p>=.5)==y for p,y in zip(ps,labels)), 'calibration':bins,
            'ece':sum(b['n']*abs(b['predicted']-b['observed']) for b in bins)/len(ps)}


def discussion(model, row, prediction, extra_reasons=None):
    probs = prediction['probabilities']
    transcript = []
    for name in EXPERTS:
        if name=='trend':
            text=f"Contract Up-price drift is {row['drift']:+.3f}. I extend it, then apply training-only calibration."
        elif name=='reversion':
            text=f"Trend's drift may reverse. I subtract half that drift before training-only calibration."
        else:
            text='I propagate the three-state transition matrix to the window end and map states to training outcomes.'
        transcript.append({'role':name, 'reply_to': 'trend' if name=='reversion' else None,
                           'p_up':probs[name], 'regime':regime(probs[name]), 'text':text})
    transcript.append({'role':'supervisor', 'reply_to':'all experts', 'p_up':probs['ensemble'],
                       'regime':prediction['regime'], 'text':f"Validation-set weights combine the experts. Disagreement range: {prediction['disagreement']:.3f}."})
    reasons = list(extra_reasons or [])
    if max(row['availability_timestamps'], default=0)>row['decision']:
        reasons.append('future_input')
    if model.get('fit_cutoff', model['training_latest_resolution']) >= row['decision']:
        reasons.append('model_trained_after_decision')
    if prediction['disagreement']>.25:
        reasons.append('experts_disagree')
    if row['asset']=='natgas':
        reasons.append('futures_contract_month_unverified')
    transcript.append({'role':'risk reviewer', 'reply_to':'supervisor', 'text':
        'No bet: '+', '.join(reasons) if reasons else 'Timestamp checks passed; quote, fee, edge and stake checks still apply.'})
    return {'slug':row['slug'], 'asset':row['asset'], 'decision':row['decision'], 'model_version':model['version'],
            'data_mode':row['data_mode'], 'prediction':prediction, 'messages':transcript, 'risk_flags':reasons,
            'input_timestamps':row['input_timestamps'], 'availability_timestamps':row['availability_timestamps'],
            'raw_ids':row['raw_ids'], 'weights':model['weights']}


def fee_per_share(price, schedule, enabled=True):
    if enabled is False:
        return 0.
    if not schedule:
        return None
    try:
        exponent, rate = float(schedule.get('exponent', -1)), float(schedule['rate'])
    except (TypeError, ValueError, KeyError):
        return None
    if exponent != 1 or not math.isfinite(rate) or not 0 <= rate <= 1:
        return None
    return rate*price*(1-price)


def size_bet(p, ask, bankroll, config, schedule, enabled=True, size_available=None):
    if ask is None or not 0 < ask < 1 or bankroll <= 0:
        return {'stake':0., 'reason':'invalid_quote_or_bankroll'}
    execution = ask+config['slippage_per_share']
    if execution >= 1:
        return {'stake':0., 'reason':'cost_exceeds_payout'}
    fee = fee_per_share(execution, schedule, enabled)
    if fee is None:
        return {'stake':0., 'reason':'fee_schedule_unknown'}
    cost = execution+fee
    p_safe = max(0., p-config['probability_haircut'])
    edge = p_safe-cost
    if edge < config['min_edge'] or cost >= 1:
        return {'stake':0., 'reason':'edge_below_threshold', 'edge':edge, 'cost_per_share':cost}
    full_kelly = max(0., (p_safe-cost)/(1-cost))
    fraction = min(config['stake_cap'], config['kelly_fraction']*full_kelly)
    stake = bankroll*fraction
    if size_available is not None:
        stake = min(stake, max(0,size_available)*cost)
    return {'stake':stake, 'shares':stake/cost, 'cost_per_share':cost,
            'fee_per_share':fee, 'execution_price':execution, 'full_kelly':full_kelly,
            'fraction':stake/bankroll, 'edge':edge, 'p_conservative':p_safe, 'reason':'eligible'}


def simulate(rows, forecasts, config, addon, mode='kelly'):
    # Historical quotes are observations, not ask-side execution records.
    bankroll = config['initial_bankroll_per_asset']
    peak = bankroll
    drawdown = 0.
    trades, curve = [], []
    for row, pred in zip(rows, forecasts):
        if pred['disagreement']>.25:
            continue
        offers = []
        for side, p, price in [('Up', pred['probabilities']['ensemble'], row['up_price']),
                                ('Down', 1-pred['probabilities']['ensemble'], row['down_price'])]:
            sizing = size_bet(p, price+addon, bankroll, config, row['fee_schedule'], row.get('fees_enabled'))
            if sizing['stake']>0:
                offers.append((side,sizing))
        if not offers:
            continue
        side,sizing = max(offers,key=lambda x:x[1]['edge'])
        if mode=='flat':
            sizing['stake']=bankroll*config['stake_cap']
            sizing['shares']=sizing['stake']/sizing['cost_per_share']
        won = (row['y']==1) == (side=='Up')
        payout = sizing['shares'] if won else 0.
        pnl=payout-sizing['stake']
        bankroll+=pnl
        peak=max(peak,bankroll)
        drawdown=max(drawdown,1-bankroll/peak)
        trades.append({'slug':row['slug'],'decision':row['decision'],'side':side,'won':won,'pnl':pnl,**sizing})
        curve.append({'t':row['end'],'equity':bankroll})
    return {'mode':'illustrative_historical_'+mode,'ask_addon':addon,'trades':len(trades),
            'net_pnl':bankroll-config['initial_bankroll_per_asset'],'ending_equity':bankroll,
            'max_drawdown':drawdown, 'hit_rate':statistics.mean(t['won'] for t in trades) if trades else None,
            'equity':curve,'trade_log':trades,
            'limitation':'Assumed ask markup and immediate settlement; no historical depth or verified quote arrival times. Not executable evidence.'}


def block_interval(rows, forecasts):
    groups=defaultdict(list)
    for r,f in zip(rows,forecasts):
        d=datetime.fromtimestamp(r['decision'],timezone.utc).date().isoformat()
        p=f['probabilities']
        groups[d].append((p['ensemble']-r['y'])**2-(p['market']-r['y'])**2)
    means=[statistics.mean(v) for v in groups.values()]
    if len(means)<5:
        return {'days':len(means),'interval':None,'reason':'Fewer than five daily blocks; uncertainty estimate withheld'}
    rng=random.Random(20261209)
    boot=sorted(statistics.mean(rng.choices(means,k=len(means))) for _ in range(1000))
    return {'days':len(means),'interval':[boot[24],boot[974]],
            'meaning':'Equal-day bootstrap interval for ensemble minus market Brier; negative is better. Exploratory, not a trading-edge proof.'}


def evaluate(asset, config, frozen=None):
    rows,excluded=frozen if frozen is not None else dataset(asset,config)
    n=len(rows)
    minimum=config['min_train']+config['min_validation']+config['min_test']
    result={'asset':asset,'eligible':n,'excluded':excluded,'model_version':MODEL_VERSION,
            'data_mode':'real_public_data_historical_reconstruction',
            'limitations':['No raw Chainlink intrawindow reports; models use contract-price information.',
              'Historical bucket availability is assumed at timestamp + resolution; original receipt times are absent.',
              'NATGAS contract rolls are unverified; live paper bets on NATGAS are blocked.',
              'Historical price observations are not executable asks. Profit scenarios are illustrative.']}
    if n<minimum:
        return {**result,'status':'insufficient_data','needed':minimum},None,[]
    train_end=max(config['min_train'],int(n*.5))
    val_end=max(train_end+config['min_validation'],int(n*.7))
    if n-val_end<config['min_test']:
        val_end=n-config['min_test']
    train=[r for r in rows[:train_end] if r['resolved_at']<rows[train_end]['decision']]
    validation=[r for r in rows[train_end:val_end] if r['resolved_at']<rows[val_end]['decision']]
    test=rows[val_end:]
    if len(train)<config['min_train'] or len(validation)<config['min_validation']:
        return {**result,'status':'insufficient_resolved_training_data'},None,[]
    model=calibrate_weights(fit(train),validation)
    predictions=[forecast(model,r) for r in test]
    audits=[{**discussion(model,r,f), 'outcome':r['y']} for r,f in zip(test,predictions)]
    result.update({'status':'evaluated','splits':{'train':len(train),'validation':len(validation),'test':len(test),
                    'purged_for_late_resolution': n-len(train)-len(validation)-len(test),
                    'test_start':test[0]['decision'],'test_end':test[-1]['end']},'weights':model['weights'],
                   'transition_matrix':model['matrix'],'transition_counts':model['transition_counts'],
                   'regime_counts':dict(Counter(f['regime'] for f in predictions)),
                   'metrics':{name:metrics([p['probabilities'][name] for p in predictions],[r['y'] for r in test])
                              for name in ('coin_flip','frequency','market',*EXPERTS,'ensemble')},
                   'uncertainty':block_interval(test,predictions),
                   'scenarios':[simulate(test,predictions,config,addon,mode)
                                for addon,mode in ((.01,'kelly'),(.02,'kelly'),(.05,'kelly'),(.02,'flat'))],
                   'no_bet':{'net_pnl':0,'trades':0}, 'evidence':'No verified executable edge established'})
    # Expanding walk-forward check: train and calibrate on prior resolved windows only.
    walk=[]
    for i in range(val_end,n):
        previous=[r for r in rows[:i] if r['resolved_at']<rows[i]['decision']]
        cut=len(previous)-config['min_validation']
        if cut<config['min_train']:
            continue
        validation_start=previous[cut]['decision']
        past_train=[r for r in previous[:cut] if r['resolved_at']<validation_start]
        if len(past_train)<config['min_train']:
            continue
        evolving=calibrate_weights(fit(past_train),previous[cut:])
        f=forecast(evolving,rows[i])
        walk.append((rows[i],f))
    result['walk_forward']={'n':len(walk),'ensemble':metrics([f['probabilities']['ensemble'] for r,f in walk],[r['y'] for r,f in walk]),
                            'market':metrics([r['p'] for r,f in walk],[r['y'] for r,f in walk])}
    # Live model uses only resolved observations as of build time; same fixed recipe.
    now=time.time()
    current=[r for r in rows if r['resolved_at']<now]
    cut=len(current)-config['min_validation']
    live_train=[r for r in current[:cut] if r['resolved_at']<current[cut]['decision']]
    live_model=calibrate_weights(fit(live_train),current[cut:])
    live_model['built_at']=now
    live_model['asset']=asset
    live_model['config_sha256']=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
    return result,live_model,audits


def run(config, progress=lambda x:None):
    started=time.time()
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+str(time.time_ns())[-6:]
    folder=store.ROOT/'reports'/'runs'/run_id
    folder.mkdir(parents=True)
    results,models={},{}
    frozen={a:dataset(a,config) for a in config['assets']}
    for asset in config['assets']:
        progress('Evaluating '+asset)
        result,model,audits=evaluate(asset,config,frozen[asset])
        results[asset]=result
        if model:
            models[asset]=model
        (folder/(asset+'-audit.jsonl')).write_text('\n'.join(json.dumps(a) for a in audits),encoding='utf-8')
        if time.time()-started>config['job_timeout_seconds']:
            raise TimeoutError('Research runtime cap exceeded')
    code_hash=hashlib.sha256(b''.join(p.read_bytes() for p in sorted((store.ROOT/'regime_lab').glob('*.py')))).hexdigest()
    data_hash=hashlib.sha256(json.dumps({a:frozen[a][0] for a in config['assets']},sort_keys=True).encode()).hexdigest()
    (folder/'dataset.json').write_text(json.dumps(frozen),encoding='utf-8')
    report={'run_id':run_id,'created':time.time(),'duration_seconds':time.time()-started,'config':config,
            'code_sha256':code_hash,'dataset_sha256':data_hash,'synthetic':False,'results':results,
            'selection_policy':'Fixed expert formulas; weights learned on chronological validation only. No test-set parameter selection.'}
    (folder/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (folder/'models.json').write_text(json.dumps(models,indent=2),encoding='utf-8')
    (store.ROOT/'reports'/'latest.json').write_text(json.dumps({'run_id':run_id}),encoding='utf-8')
    return report,models


def latest():
    path=store.ROOT/'reports'/'latest.json'
    if not path.exists():
        return None,{}
    run_id=json.loads(path.read_text())['run_id']
    folder=store.ROOT/'reports'/'runs'/run_id
    return json.loads((folder/'report.json').read_text()),json.loads((folder/'models.json').read_text())
