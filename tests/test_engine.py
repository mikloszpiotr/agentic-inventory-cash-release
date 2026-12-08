from pathlib import Path
import unittest

from inventory_agent.engine import Dataset, analyze, stress_violations

ROOT = Path(__file__).resolve().parents[1]


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.data = Dataset.model_validate_json((ROOT / "data/demo.json").read_text(encoding="utf-8-sig"))

    def test_demo_totals_and_stress(self):
        base, stress = analyze(self.data), analyze(self.data, 1500)
        self.assertEqual(base.net_cash_cents, 294100)
        self.assertEqual(stress.net_cash_cents, 166550)
        self.assertEqual(set(stress_violations(base, stress)),
                         {"FILTER-A/WAR", "TUBING-B/WAR", "PACK-C/LON"})

    def test_cuts_meet_service_and_are_maximal(self):
        for result in analyze(self.data).decisions:
            if not result.cancel_units:
                continue
            with self.subTest(sku=result.sku):
                row = next(item for item in self.data.positions if item.sku == result.sku)
                self.assertGreaterEqual(result.proposed_filled, result.baseline_filled)
                self.assertGreaterEqual(result.proposed_filled * 10000,
                                        result.total_demand * row.target_fill_bps)
                self.assertGreaterEqual(result.retained_units, row.minimum_units)
                self.assertLessEqual(result.cancel_units, row.cancellable_unpaid_units)
                lower = result.retained_units - 1
                self.assertTrue(
                    lower < row.minimum_units
                    or row.planned_units - lower > row.cancellable_unpaid_units
                    or sum(min(lower, units) for units in row.demand_samples) < result.baseline_filled
                )

    def test_guardrails_block_ineligible_positions(self):
        decisions = {row.sku: row for row in analyze(self.data).decisions}
        for sku, reason in {"CRITICAL-D": "protected", "SENSOR-E": "baseline_gap",
                            "ADAPTER-F": "no_demand_evidence", "VALVE-G": "nonpositive_cash"}.items():
            with self.subTest(sku=sku):
                self.assertEqual(decisions[sku].status, reason)
                self.assertEqual(decisions[sku].cancel_units, 0)

