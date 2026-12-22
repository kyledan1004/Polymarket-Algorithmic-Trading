"""Synthetic fixtures test software behavior; they are not strategy evidence."""
import copy
import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from regime_lab import live, providers, research, store

CONFIG = json.loads((store.ROOT/'config.json').read_text())


def fixture_rows(n=180):
    rng = random.Random(712)
    rows = []
    for i in range(n):
        start = 1700000100+i*900
        p = rng.uniform(.2,.8)
        rows.append({'slug': f'japan225-updown-15m-{start}', 'asset': 'japan225',
                     'start': start, 'end': start+900, 'decision': start+300,
                     'resolved_at': start+910, 'p': p, 'drift': rng.uniform(-.1,.1),
                     'up_price': p, 'down_price': 1-p, 'y': int(rng.random()<p),
                     'path': [{'t':start+t*60,'p':research.clamp(p+rng.uniform(-.15,.15))} for t in range(14)],
                     'fee_schedule': {'rate':.01,'exponent':1}, 'fees_enabled':True,
                     'input_timestamps':[start+240,start+240,start+60],
                     'availability_timestamps':[start+300,start+300,start+120],
                     'raw_ids':[1], 'data_mode':'synthetic_test_fixture'})
    return rows


def fixture_market():
    start=1700000100
    return {'slug':f'japan225-updown-15m-{start}','asset':'japan225','start':start,'end':start+900,
            'received':start+290,'opening':59000.,'closed':False,'flags':[],'accepting_orders':True,
            'fee_schedule':{'rate':.01,'exponent':1},'fees_enabled':True,'raw_id':1}


def fixture_book(side='Up', observed=1700000400):
    return {'side':side,'bid':.44,'ask':.46,'mid':.45,'spread':.02,'ask_size':100,
            'min_size':1,'observed':observed,'received':observed+.1,'raw_id':2}


class TimingTests(unittest.TestCase):
    def test_bucket_is_not_available_until_end_and_settlement_is_excluded(self):
        points=[{'observed':240,'resolution':60,'price':.4},
                {'observed':299,'resolution':60,'price':.8},
                {'observed':300,'resolution':0,'price':1}]
        self.assertEqual(research.at_or_before(points,300,120)['price'],.4)
        self.assertIsNone(research.at_or_before(points,299,30))

    def test_receipt_time_prevents_using_late_arriving_live_quote(self):
        before=fixture_book(observed=100)
        before['received']=101
        delayed=fixture_book(observed=102)
        delayed['received']=112
        self.assertEqual(live.book_before([before,delayed],'Up',110,20),before)
        self.assertIsNone(live.book_before([before],'Up',130,20))

    def test_holdout_labels_and_future_path_do_not_change_frozen_predictions(self):
        rows=fixture_rows()
        result,model,audits=research.evaluate('japan225',CONFIG,(rows,{}))
        changed=copy.deepcopy(rows)
        start=result['splits']['test_start']
        for r in changed:
            if r['decision']>=start:
                r['y']=1-r['y']
                r['path']=[{'t':r['end']-60,'p':.99}]
        result2,model2,audits2=research.evaluate('japan225',CONFIG,(changed,{}))
        self.assertEqual([a['prediction'] for a in audits],[a['prediction'] for a in audits2])
        self.assertTrue(all('future_input' not in a['risk_flags'] and
                            'model_trained_after_decision' not in a['risk_flags'] for a in audits))
        self.assertNotEqual(result['metrics']['ensemble']['brier'],result2['metrics']['ensemble']['brier'])

    def test_late_resolutions_purged_before_training(self):
        rows=fixture_rows()
        rows[0]['resolved_at']=rows[-1]['end']+1000
        result,model,audits=research.evaluate('japan225',CONFIG,(rows,{}))
        self.assertEqual(result['splits']['purged_for_late_resolution'],1)
        self.assertNotIn(rows[0]['slug'],model['training_slugs'])

    def test_insufficient_data_does_not_fabricate_model(self):
        result,model,audits=research.evaluate('japan225',CONFIG,(fixture_rows(20),{}))
        self.assertEqual(result['status'],'insufficient_data')
        self.assertIsNone(model)
        self.assertFalse(audits)


class MathTests(unittest.TestCase):
    def test_kelly_uses_binary_share_cost(self):
        c={**CONFIG,'probability_haircut':0,'slippage_per_share':0,'min_edge':0,'stake_cap':1,'kelly_fraction':.25}
        s=research.size_bet(.6,.5,1000,c,None,False)
        self.assertAlmostEqual(s['full_kelly'],.2)
        self.assertAlmostEqual(s['stake'],50)
        self.assertAlmostEqual(s['shares'],100)

    def test_costs_and_missing_fees_can_prevent_trade(self):
        self.assertEqual(research.size_bet(.53,.5,1000,CONFIG,{'rate':.01,'exponent':1})['stake'],0)
        self.assertEqual(research.size_bet(.8,.5,1000,CONFIG,None)['reason'],'fee_schedule_unknown')
        self.assertEqual(research.size_bet(.8,.5,1000,CONFIG,{'rate':.01,'exponent':2})['stake'],0)
        self.assertEqual(research.size_bet(.8,.5,1000,CONFIG,{'exponent':1})['stake'],0)

    def test_stake_cap_and_depth(self):
        s=research.size_bet(.9,.4,1000,CONFIG,{'rate':.01,'exponent':1},True,2)
        self.assertLessEqual(s['stake'],10)
        self.assertAlmostEqual(s['shares'],2)

    def test_markov_transition_rows_normalized(self):
        model=research.fit(fixture_rows(70))
        for row in model['matrix']:
            self.assertAlmostEqual(sum(row),1)
        forecast=research.forecast(model,fixture_rows(1)[0])
        self.assertAlmostEqual(sum(forecast['terminal_regime_probabilities'].values()),1)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory(prefix='regime-lab-tests-')
        self.db_patch=patch.object(store,'DB',Path(self.folder.name)/'test.sqlite3')
        self.db_patch.start()
        store.initialize()

    def tearDown(self):
        self.db_patch.stop()
        self.folder.cleanup()

    def test_raw_provenance_and_repeated_import_are_preserved(self):
        raw,received=store.archive('https://example.test/fixture','{"synthetic":true}')
        points=[{'timestamp':100,'price':.5,'resolution_seconds':60}]
        store.save_points('fixture','Up',points,raw,received)
        store.save_points('fixture','Up',points,raw,received)
        self.assertEqual(len(store.points('fixture')),1)
        self.assertEqual(store.points('fixture')[0]['raw_id'],raw)

    def test_unsorted_order_book_uses_actual_bid_and_ask(self):
        payload={'bids':[{'price':'.3','size':'20'},{'price':'.45','size':'4'}],
                 'asks':[{'price':'.9','size':'10'},{'price':'.6','size':'5'},
                         {'price':'.01','size':'0'},{'price':'.6','size':'3'}],
                 'timestamp':'1700000000000','min_order_size':'2'}
        with patch.object(providers,'get',return_value=(payload,1,1700000001)):
            b=providers.order_book({'slug':'fixture','tokens':{'Up':'token'}},'Up')
        self.assertEqual(b['bid'],.45)
        self.assertEqual(b['ask'],.6)
        self.assertEqual(b['ask_size'],8)

    def test_paper_cash_reserved_duplicate_prevented_and_settlement_idempotent(self):
        m=fixture_market();t=m['start']+300
        books={side:fixture_book(side,t) for side in ('Up','Down')}
        prediction={'probabilities':{'ensemble':.8}}
        first=live.attempt_trade(m,t,prediction,books,CONFIG,[],t+1)
        second=live.attempt_trade(m,t,prediction,books,CONFIG,[],t+1)
        self.assertEqual(first['status'],'paper_opened')
        self.assertEqual(second['status'],'already_recorded')
        self.assertAlmostEqual(live.account('japan225',CONFIG)['cash'],1000-first['stake'])
        m.update({'payouts':{'Up':.5,'Down':.5},'received':t+1000})
        self.assertTrue(live.settle(m))
        self.assertFalse(live.settle(m))
        self.assertAlmostEqual(live.account('japan225',CONFIG)['realized_pnl'],first['shares']*.5-first['stake'])
        self.assertEqual(live.account('japan225',CONFIG)['reserved_cost'],0)

    def test_natgas_and_stale_books_block_paper_entry(self):
        m=fixture_market();t=m['start']+300
        books={side:fixture_book(side,t-100) for side in ('Up','Down')}
        result=live.attempt_trade(m,t,{'probabilities':{'ensemble':.8}},books,CONFIG,[],t+1)
        self.assertIn('up_book_stale_or_unavailable',result['reasons'])
        m['asset']='natgas';m['roll_verified']=False
        books={side:fixture_book(side,t) for side in ('Up','Down')}
        result=live.attempt_trade(m,t,{'probabilities':{'ensemble':.8}},books,CONFIG,[],t+1)
        self.assertIn('futures_contract_month_unverified',result['reasons'])
        self.assertEqual(store.paper_rows(),[])

    def test_closed_market_no_trade_and_signal_metadata_cannot_arrive_late(self):
        m=fixture_market();t=m['start']+300;m['closed']=True;m['received']=t+1
        books={side:fixture_book(side,t) for side in ('Up','Down')}
        result=live.attempt_trade(m,t,{'probabilities':{'ensemble':.8}},books,CONFIG,[],t+2)
        self.assertIn('market_closed',result['reasons'])
        self.assertIn('market_metadata_not_captured_before_decision',result['reasons'])

    def test_non_accepting_market_and_expired_heartbeat(self):
        m=fixture_market();t=m['start']+300;m['accepting_orders']=False
        books={side:fixture_book(side,t) for side in ('Up','Down')}
        result=live.attempt_trade(m,t,{'probabilities':{'ensemble':.8}},books,CONFIG,[],t+1)
        self.assertIn('market_not_confirmed_accepting_orders',result['reasons'])
        with patch.object(research,'latest',return_value=(None,{})):
            engine=live.Engine(CONFIG)
        with patch.object(live.time,'time',return_value=100):
            engine.heartbeat(True)
            self.assertTrue(engine.snapshot()['collecting'])
        with patch.object(live.time,'time',return_value=121):
            self.assertFalse(engine.snapshot()['collecting'])


class ProviderTests(unittest.TestCase):
    def metadata(self):
        return {'slug':'japan225-updown-15m-1700000100','endDate':1700001000,
                'eventStartTime':1700000100,'startDate':1600000000,
                'outcomes':'["Up","Down"]','version':'v2','positionIds':['u','d'],
                'resolutionSource':providers.ASSETS['japan225']['source'],
                'description':'Up if greater than or equal to opening',
                'closed':True,'resolutionStatus':'resolved','outcomePrices':'["1","0"]'}

    def test_equal_boundary_resolves_up_and_listing_time_is_not_open(self):
        m=providers.normalize(self.metadata(),{'eventMetadata':{'priceToBeat':50000,'finalPrice':50000}},'japan225',1,1700001100)
        self.assertEqual(m['start'],1700000100)
        self.assertEqual(m['tokens'],{'Up':'u','Down':'d'})
        self.assertEqual(m['outcome'],1)
        self.assertEqual(m['flags'],[])

    def test_split_and_fallback_outcomes_are_flagged(self):
        base=self.metadata();base['outcomePrices']='["0.5","0.5"]'
        m=providers.normalize(base,{},'japan225',1,1700001100)
        self.assertIsNone(m['outcome'])
        self.assertIn('split_or_void_resolution',m['flags'])
        m=providers.normalize(self.metadata(),{'eventMetadata':{'priceToBeat':50000,'finalPrice':49000}},'japan225',1,1700001100)
        self.assertIn('boundary_outcome_mismatch_or_fallback',m['flags'])


if __name__=='__main__':
    unittest.main()
