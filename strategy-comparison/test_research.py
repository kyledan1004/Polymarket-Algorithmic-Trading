import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import research as study


class StrategyComparisonTests(unittest.TestCase):
    def test_six_matched_days_are_not_enough_for_cointegration_test(self):
        btc = {f"2026-12-{day:02d}": float(day) for day in range(16, 22)}
        sports = {f"2026-12-{day:02d}": float(22 - day) for day in range(16, 22)}

        result = study.paired_daily_returns(btc, sports)

        self.assertEqual(result["n_days"], 6)
        self.assertAlmostEqual(result["pearson_correlation"], -1.0)
        self.assertEqual(result["cointegration"]["status"], "not_tested")

    def test_day_bootstrap_is_suppressed_with_too_few_clusters(self):
        rows = [
            {"start": int(dt.datetime(
                2026, 12, day, tzinfo=dt.timezone.utc).timestamp()), "roi": 0.1}
            for day in (20, 21)
        ]

        self.assertIsNone(study.day_bootstrap_interval(rows, lambda row: row["roi"]))

    def test_temperature_bundle_pays_one_when_partition_has_one_yes(self):
        events = [{
            "event_slug": "daily-temperature-test",
            "event_close_day": "2026-12-21",
            "markets": [
                {"quote": 0.45, "fee_rate": 0.0, "yes_won": True},
                {"quote": 0.45, "fee_rate": 0.0, "yes_won": False},
            ],
        }]

        scenarios, daily = study.evaluate_weather_bundle(events)

        self.assertEqual(scenarios["1c"]["net_positive_events"], 1)
        self.assertAlmostEqual(scenarios["1c"]["mean_net_pnl_per_bundle"], 0.08)
        self.assertIn("2026-12-21", daily["1"])
        self.assertEqual(scenarios["3c"]["net_positive_events"], 1)

    def test_weather_favorite_net_accounts_for_cost_and_winner(self):
        events = [{
            "event_close_day": "2026-12-21",
            "entry_timestamp": int(dt.datetime(
                2026, 12, 21, tzinfo=dt.timezone.utc).timestamp()),
            "markets": [
                {"quote": 0.9, "fee_rate": 0.0, "yes_won": True},
                {"quote": 0.6, "fee_rate": 0.0, "yes_won": False},
            ],
        }]

        results, _ = study.evaluate_weather_favorite(events)

        self.assertEqual(results["75"]["trades"], 1)
        self.assertEqual(results["75"]["wins"], 1)
        self.assertGreater(results["75"]["one_share_net_pnl"], 0)

    def test_btc_daily_roi_is_net_pnl_per_dollar_spent(self):
        prediction = {
            "duration": 3600,
            "slot": "5m-to-close",
            "start": int(dt.datetime(
                2026, 12, 21, tzinfo=dt.timezone.utc).timestamp()),
            "probabilities": {"brownian": 0.7},
            "costs": {"up": 0.6, "down": 0.4},
            "winner_up": True,
        }
        with patch.object(study.btc, "build_predictions", return_value=[prediction]):
            result = study.btc_strategy_daily_returns([], [])

        self.assertAlmostEqual(
            result["daily_mean_roi"]["2026-12-21"], (1 / 0.6) - 1
        )

    def test_sports_daily_roi_averages_threshold_qualified_trades(self):
        payload = {
            "games": [
                {"date": "2026-12-21", "entry": {}, "quote": 0.8,
                 "won": True, "fee": 0.01},
                {"date": "2026-12-21", "quote": 0.9, "won": True, "fee": 0.0},
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False) as file:
            json.dump(payload, file)
            path = file.name
        try:
            result = study.sports_strategy_daily_returns(Path(path))
        finally:
            os.unlink(path)

        self.assertEqual(result["trades"], 1)
        self.assertAlmostEqual(result["daily_mean_roi"]["2026-12-21"],
                               (1 - 0.81 - 0.01 * 0.81 * 0.19)
                               / (0.81 + 0.01 * 0.81 * 0.19))

    def test_cli_bounds_are_validated(self):
        args = study.parse_args([
            "--as-of", "2026-12-22T15:15:00Z",
            "--weather-days", "30",
            "--max-weather-events", "300",
            "--workers", "8",
        ])
        self.assertEqual(args.weather_days, 30)
        self.assertEqual(args.max_weather_events, 300)

    def test_date_parse_normalizes_to_utc(self):
        result = study.parse_datetime("2026-12-22T10:15:00-05:00")
        self.assertEqual(result, dt.datetime(2026, 12, 22, 15, 15, tzinfo=dt.timezone.utc))


if __name__ == "__main__":
    unittest.main()
