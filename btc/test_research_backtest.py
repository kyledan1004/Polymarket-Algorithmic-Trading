import unittest

import research_backtest as study


class ResearchBacktestTests(unittest.TestCase):
    def test_brownian_probability_is_neutral_at_target(self):
        probability = study.brownian_up_probability(100, 100, 0.001, 5)
        self.assertAlmostEqual(probability, 0.5)

    def test_brownian_confidence_moves_toward_half_as_volatility_rises(self):
        low_vol = study.brownian_up_probability(101, 100, 0.001, 10)
        high_vol = study.brownian_up_probability(101, 100, 0.01, 10)
        self.assertGreater(low_vol, high_vol)
        self.assertGreater(high_vol, 0.5)

    def test_fee_and_slippage_raise_share_cost(self):
        cost = study.fee_adjusted_cost(0.5, 0.05, 0.01)
        self.assertGreater(cost, 0.51)

    def test_kelly_does_not_stake_without_positive_edge(self):
        self.assertEqual(study.kelly_fraction(0.49, 0.5), 0)
        self.assertAlmostEqual(study.kelly_fraction(0.6, 0.5), 0.2)

    def test_training_excludes_markets_not_resolved_by_the_cutoff(self):
        records = [
            {"settled_at": 99},
            {"settled_at": 100},
            {"settled_at": 101},
        ]
        self.assertEqual(study.settled_before(records, 99, 101), records[:2])

    def test_markov_projection_uses_absorbing_outcome_state(self):
        matrix = [[0.0] * study.MARKOV_STATES for _ in range(study.MARKOV_STATES)]
        for state in range(study.MARKOV_STATES):
            matrix[state][state] = 1.0
        current = study.quote_state(0.4)
        matrix[current] = [0.0] * study.MARKOV_STATES
        matrix[current][-1] = 1.0
        self.assertEqual(study.markov_up_probability(matrix, 0.4, 1), 1.0)

    def test_markov_transitions_respect_history_granularity(self):
        markets = []
        for index in range(500):
            start = index * 10000
            history = [
                {"timestamp": start + 30, "price": 0.4, "resolution_seconds": 300},
                {"timestamp": start + 390, "price": 0.5, "resolution_seconds": 300},
            ]
            minute_history = [{**point, "resolution_seconds": 60} for point in history]
            markets.append({
                "start": start,
                "end": start + 900,
                "winner": "up",
                "histories": {"5m": {"up": history}, "1m": {"up": minute_history}},
            })

        self.assertIsNotNone(study.build_markov_matrix(
            markets, 900, "5m", bucket_seconds=300))
        self.assertIsNone(study.build_markov_matrix(
            markets, 900, "1m", bucket_seconds=60))

    def test_market_resolution_requires_chainlink_rule_and_consistent_final_value(self):
        raw = {
            "slug": "btc-updown-15m-1797916500",
            "version": "v2",
            "closedTime": "2026-12-22 05:30:26.251112+00",
            "positionIds": ["up-token", "down-token"],
            "outcomes": '["Up","Down"]',
            "outcomePrices": '["1","0"]',
            "feesEnabled": True,
            "feeSchedule": {"rate": 0.05},
            "description": "Resolves using the Chainlink Bitcoin TWAP.",
            "resolutionSource": "https://data.chain.link/streams/btc-usd-twap-60s-streams",
            "events": [{
                "slug": "btc-updown-15m-1797916500",
                "eventMetadata": {"priceToBeat": 100, "finalPrice": 101},
            }],
        }
        market, reason = study.market_resolution(raw, 900)
        self.assertIsNone(reason)
        self.assertEqual(market["winner"], "up")
        self.assertEqual(market["up_token"], "up-token")

        del raw["closedTime"]
        market, reason = study.market_resolution(raw, 900)
        self.assertIsNone(market)
        self.assertIn("closedTime", reason)

        raw["closedTime"] = "2026-12-22 05:30:26.251112+00"
        raw["events"][0]["eventMetadata"]["finalPrice"] = 99
        market, reason = study.market_resolution(raw, 900)
        self.assertIsNone(market)
        self.assertIn("disagrees", reason)

    def test_cost_sensitivity_reduces_positive_trade_return_as_slippage_rises(self):
        probabilities = {name: 0.8 for name in study.MODELS}
        row = {
            "start": 1_800_000_000,
            "timestamp": 1_800_000_300,
            "duration": 900,
            "slot": "5m-after-open",
            "winner_up": True,
            "probabilities": probabilities,
            "up_quote": 0.6,
            "down_quote": 0.4,
            "costs": {
                "up": study.fee_adjusted_cost(0.6, 0.05, 0.01),
                "down": study.fee_adjusted_cost(0.4, 0.05, 0.01),
            },
            "market": {"fee_rate": 0.05},
        }
        result = study.summarize([row], {}, 1.0)["groups"][0]["cost_sensitivity"]
        self.assertGreater(
            result["0c"]["brownian"]["edge_net_per_dollar"],
            result["3c"]["brownian"]["edge_net_per_dollar"])


if __name__ == "__main__":
    unittest.main()
