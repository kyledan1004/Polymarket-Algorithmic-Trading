import datetime as dt
import unittest
from unittest.mock import patch

import entry_rule_study as study


class EntryRuleStudyTests(unittest.TestCase):
    def test_entry_offsets_match_requested_minutes_to_close(self):
        self.assertEqual(study.ENTRY_RULES["1h_last5m"], {
            "duration": 3600, "offset": 3300, "bucket": 300,
        })
        self.assertEqual(study.ENTRY_RULES["15m_last2m"], {
            "duration": 900, "offset": 780, "bucket": 60,
        })

    def test_lag_features_use_only_supplied_prior_results(self):
        markets = [
            {"winner": result}
            for result in ("down", "down", "up", "up")
        ]

        features = study._lag_features(markets)

        self.assertEqual(features["lag1_up"], 1.0)
        self.assertEqual(features["lag2_up"], 1.0)
        self.assertAlmostEqual(features["lag_markov_probability"], 2 / 3)
        self.assertAlmostEqual(features["up_rate_20"], 12 / 24)

    def test_paper_trade_follows_signal_side_not_better_priced_opposite_side(self):
        costs = {"up": 0.99, "down": 0.01}

        self.assertIsNone(study.trade_for_signal(0.9, costs))
        self.assertIsNone(study.trade_for_signal(0.5, costs))
        costs["up"] = 0.98
        self.assertEqual(study.trade_for_signal(0.99, costs), ("up", 0.99, 0.98))

    def test_short_holdout_does_not_claim_a_day_bootstrap_interval(self):
        rows = [
            {"start": int(dt.datetime(
                2026, 12, day, tzinfo=dt.timezone.utc).timestamp()), "pnl": 0.1}
            for day in range(15, 23)
        ]

        self.assertIsNone(study.day_bootstrap_interval(rows, lambda row: row["pnl"]))

    def test_brownian_value_selector_can_differ_from_directional_signal(self):
        row = {
            "start": 1_800_000_000,
            "entry_timestamp": 1_800_000_300,
            "winner_up": False,
            "probabilities": {
                name: 0.9 for name in (
                    "spot-side", "brownian", "brownian-value", "lag-markov",
                    "logistic", "shallow-tree", "market",
                )
            },
            "up_quote": 0.97,
            "down_quote": 0.03,
            "fee_rate": 0.0,
        }

        results = study.score_predictions([row], 1)

        self.assertEqual(results["brownian"]["trades"], 0)
        self.assertEqual(results["brownian-value"]["trades"], 1)
        self.assertEqual(results["brownian-value"]["trade_win_rate"], 1.0)

    def test_market_rows_use_exact_horizon_entries_and_drop_after_cutoff(self):
        start = 1_800_000_000
        market = {
            "start": start,
            "end": start + 3600,
            "settled_at": start + 3605,
            "winner": "up",
            "target": 100.0,
            "fee_rate": 0.0,
        }
        frame = {
            "timestamp": start + 3300,
            "spot": 101.0,
            "target": 100.0,
            "return_5m": 0.001,
            "above_target": True,
            "hour": 12,
            "weekday": 1,
            "up_quote": 0.7,
            "down_quote": 0.3,
            "quote_age": {"up": 30, "down": 40},
            "fee_rate": 0.0,
        }
        cutoff = dt.datetime.fromtimestamp(
            start + 4000, dt.timezone.utc)
        with patch.object(study.btc, "make_entry", return_value=frame) as make_entry, \
                patch.object(study.btc, "realized_sigma_per_minute", return_value=0.001), \
                patch.object(study.btc, "brownian_up_probability", return_value=0.8):
            rows = study.build_observations([market], [], cutoff)

        self.assertEqual(len(rows), 1)
        make_entry.assert_called_once_with(market, [], "1h_last5m", 3300, 300)
        self.assertTrue(rows[0]["above_target"])
        self.assertEqual(rows[0]["entry_timestamp"], start + 3300)

    def test_walk_forward_training_excludes_same_day_and_future_results(self):
        base = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp())
        observations = []
        for day_offset, outcomes in ((0, [False, True]), (1, [True, False])):
            for index, outcome in enumerate(outcomes):
                timestamp = base + day_offset * 86400 + index * 100
                observations.append({
                    "rule": "1h_last5m",
                    "day": study.utc_day(timestamp),
                    "entry_timestamp": timestamp,
                    "settled_at": timestamp + 10,
                    "winner_up": outcome,
                    "above_target": outcome,
                    "features": {name: 0.5 for name in study.FEATURE_NAMES},
                })
        test_start = base + 2 * 86400
        observations.append({
            "rule": "1h_last5m",
            "day": study.utc_day(test_start),
            "entry_timestamp": test_start,
            "settled_at": test_start + 10,
            "winner_up": True,
            "above_target": True,
            "features": {name: 0.5 for name in study.FEATURE_NAMES},
            "brownian_probability": 0.6,
            "market_probability": 0.55,
            "up_quote": 0.55,
            "down_quote": 0.45,
            "quote_age": {"up": 10, "down": 10},
            "fee_rate": 0.0,
        })
        cutoff = dt.datetime.fromtimestamp(test_start + 3600, dt.timezone.utc)

        scored = study.walk_forward_predictions(
            observations, cutoff, evaluation_days=1, training_days=7,
            min_training_rows=2)

        self.assertEqual(len(scored), 1)
        self.assertEqual(scored[0]["training_rows"], 4)
        self.assertEqual(scored[0]["day"], study.utc_day(test_start))
        self.assertIsNotNone(scored[0]["probabilities"]["logistic"])


if __name__ == "__main__":
    unittest.main()
