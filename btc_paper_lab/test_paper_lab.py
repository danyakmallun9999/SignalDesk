import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from paper_lab import (
    PaperOrderRequest,
    PaperRiskGuard,
    PriceEvent,
    break_even_probability,
    compute_signal,
    evaluate_vs_baselines,
    expected_value,
    verify_quote,
    volatility_position_weight,
    walk_forward_splits,
)


def _ts(hour: int) -> datetime:
    return datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc) + timedelta(hours=hour)


class TestPaperLab(unittest.TestCase):
    def test_verify_quote_exact_and_rejects_invisible_chars(self):
        src = "Short covering drove BTC gains while open interest fell 1.74%."
        self.assertTrue(verify_quote("Short covering   drove BTC gains", src))
        self.assertFalse(verify_quote("Short covering killed BTC gains", src))
        # Zero-width space mismatch must fail strict exact verification
        zwsp_src = "Microsoft \u200bwill advance its transition."
        self.assertFalse(verify_quote("Microsoft will advance its transition.", zwsp_src))
        self.assertFalse(verify_quote("", src))

    def test_compute_signal_bounds_and_verification(self):
        self.assertEqual(compute_signal(1, 0.95, 0.60, True), 0.57)
        self.assertIsNone(compute_signal(1, 0.95, 0.60, False))
        with self.assertRaises(ValueError):
            compute_signal(3, 0.5, 0.5, True)
        with self.assertRaises(ValueError):
            compute_signal(True, 0.5, 0.5, True)  # bool is not valid score
        with self.assertRaises(ValueError):
            compute_signal(1, 1.2, 0.5, True)

    def test_breakeven_and_ev(self):
        self.assertAlmostEqual(break_even_probability(0.02, 0.01, 0.001), 0.3666667, places=5)
        self.assertAlmostEqual(break_even_probability(0.01, 0.01, 0.001), 0.55, places=5)
        self.assertAlmostEqual(expected_value(0.55, 0.01, 0.01, 0.001), 0.0, places=7)

    def test_volatility_sizing_clamped(self):
        raw, clamped = volatility_position_weight(0.20, 0.8618, max_position_pct=0.20)
        self.assertGreater(raw, 0.20)
        self.assertEqual(clamped, 0.20)
        raw2, clamped2 = volatility_position_weight(0.10, 0.8618, max_position_pct=0.20)
        self.assertAlmostEqual(raw2, clamped2, places=6)

    def test_walk_forward_gap_and_strict_order(self):
        events = [
            PriceEvent(_ts(i * 24), _ts(i * 24 + 24), "BTC", 0.01 if i % 2 == 0 else -0.005, 0.5, 1)
            for i in range(12)
        ]
        splits = walk_forward_splits(events, train_size=4, test_size=2, min_gap_hours=24)
        self.assertGreaterEqual(len(splits), 1)
        for sp in splits:
            self.assertLess(sp.max_train_exit_utc, sp.min_test_entry_utc)
            self.assertGreaterEqual(sp.gap_hours, 24.0)

        # Duplicate / reversed timestamp rejected
        bad = [events[1], events[0], *events[2:]]
        with self.assertRaises(ValueError):
            walk_forward_splits(bad, train_size=2, test_size=1, min_gap_hours=24)

    def test_evaluate_vs_baselines(self):
        events = [
            PriceEvent(_ts(0), _ts(24), "BTC", 0.02, 0.6, 1),
            PriceEvent(_ts(48), _ts(72), "BTC", -0.03, -0.5, 0),
            PriceEvent(_ts(96), _ts(120), "BTC", 0.01, 0.1, -1),  # weak signal skipped
        ]
        res = evaluate_vs_baselines(events, cost_rt=0.001, signal_threshold=0.25)
        self.assertEqual(res["strategy"]["n_trades"], 2)
        self.assertIn("coin_flip_ev", res["baselines"])
        self.assertIn("buy_and_hold", res["baselines"])
        self.assertIn("keyword_10line", res["baselines"])
        self.assertGreater(res["excess_vs_best_baseline_pct"], 0.0)

    def test_hard_risk_guard_blocks_all_violations(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "guard.jsonl"
            g = PaperRiskGuard(log_path=log)
            t0 = _ts(0)

            # Live order blocked
            d_live = g.evaluate(PaperOrderRequest("BTC", "BUY", 0.10, 0.50, t0, live=True))
            self.assertFalse(d_live.accepted)
            self.assertEqual(d_live.reason, "LIVE_ORDER_BLOCKED_PAPER_ONLY")

            # Withdraw blocked
            d_wd = g.evaluate(PaperOrderRequest("BTC", "BUY", 0.10, 0.50, t0, withdraw=True))
            self.assertFalse(d_wd.accepted)
            self.assertEqual(d_wd.reason, "WITHDRAW_DISABLED")

            # Disallowed asset blocked
            d_asset = g.evaluate(PaperOrderRequest("DOGE", "BUY", 0.10, 0.50, t0))
            self.assertFalse(d_asset.accepted)
            self.assertTrue(d_asset.reason.startswith("ASSET_NOT_ALLOWED"))

            # Weak signal -> NO_ACTION
            d_weak = g.evaluate(PaperOrderRequest("BTC", "BUY", 0.10, 0.02, t0))
            self.assertFalse(d_weak.accepted)
            self.assertEqual(d_weak.status, "NO_ACTION")

            # Overweight blocked
            d_size = g.evaluate(PaperOrderRequest("BTC", "BUY", 0.25, 0.50, t0))
            self.assertFalse(d_size.accepted)
            self.assertTrue(d_size.reason.startswith("POSITION_LIMIT_EXCEEDED"))

            # Valid paper order accepted up to 10/hour
            for i in range(10):
                ok = g.evaluate(PaperOrderRequest("BTC", "BUY", 0.10, 0.50, t0 + timedelta(minutes=i)))
                self.assertTrue(ok.accepted)
                self.assertEqual(ok.status, "ACCEPTED_PAPER")
            d_rate = g.evaluate(PaperOrderRequest("BTC", "BUY", 0.10, 0.50, t0 + timedelta(minutes=15)))
            self.assertFalse(d_rate.accepted)
            self.assertTrue(d_rate.reason.startswith("RATE_LIMIT_EXCEEDED"))

            # Daily loss stop blocks next order even after 2 hours
            g.record_daily_pnl(-0.025)
            d_loss = g.evaluate(PaperOrderRequest("BTC", "BUY", 0.10, 0.50, t0 + timedelta(hours=2)))
            self.assertFalse(d_loss.accepted)
            self.assertTrue(d_loss.reason.startswith("DAILY_LOSS_STOP_HIT"))

            # Every attempt logged
            lines = log.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 17)


if __name__ == "__main__":
    unittest.main()
