import unittest

from lifecompound import effects, params
from tests.helpers import calm_market, calm_params, profile


def compiled(effect, pvals=None, prof=None, widen=None):
    return effects.compile_effect(effect, prof or profile(), pvals or calm_params(), widen)


def at(effect, x, months, rate=None, market=None, saving=0.0, wage_log=0.0, pvals=None):
    e = compiled(effect, pvals)
    if rate is None and e["rate"] is not None:
        rate = e["rate"][1]
    return effects.values_at(e, x, rate, months, market or calm_market(), saving, wage_log)


class OnceTest(unittest.TestCase):
    def test_cost_is_fixed_after_it_happens(self):
        eff = {"indicator": "money", "shape": "once", "start_month": 6, "value": -5}
        self.assertEqual(at(eff, -5.0, [3, 6, 12, 120]), [0.0, -5.0, -5.0, -5.0])

    def test_gain_does_not_grow_either(self):
        eff = {"indicator": "joy", "shape": "once", "value": 3}
        self.assertEqual(at(eff, 3.0, [0, 120]), [3.0, 3.0])


class CompoundTest(unittest.TestCase):
    def test_honor_grows_at_default_rate(self):
        eff = {"indicator": "honor", "shape": "compound", "value": 5}
        out = at(eff, 5.0, [0, 12, 120])
        self.assertAlmostEqual(out[0], 5.0)
        self.assertAlmostEqual(out[1], 5.0 * 1.09)
        self.assertAlmostEqual(out[2], 5.0 * 1.09 ** 10)

    def test_starts_later(self):
        eff = {"indicator": "growth", "shape": "compound", "value": 10, "start_month": 24}
        out = at(eff, 10.0, [12, 24, 36])
        self.assertEqual(out[0], 0.0)
        self.assertAlmostEqual(out[1], 10.0)
        self.assertAlmostEqual(out[2], 10.0 * 1.05)

    def test_explicit_negative_rate_for_idle_skill(self):
        eff = {"indicator": "growth", "shape": "compound", "value": 10, "rate": -0.04}
        self.assertAlmostEqual(at(eff, 10.0, [120])[0], 10.0 * 0.96 ** 10)

    def test_cost_does_not_grow_with_default_rate(self):
        eff = {"indicator": "honor", "shape": "compound", "value": -5}
        self.assertEqual(at(eff, -5.0, [0, 120]), [-5.0, -5.0])

    def test_cost_grows_only_when_rate_is_written(self):
        eff = {"indicator": "honor", "shape": "compound", "value": -5, "rate": 0.09}
        self.assertAlmostEqual(at(eff, -5.0, [120])[0], -5.0 * 1.09 ** 10)

    def test_indicator_without_default_rate_stays_flat(self):
        eff = {"indicator": "health", "shape": "compound", "value": 8}
        self.assertEqual(at(eff, 8.0, [120]), [8.0])

    def test_money_goes_into_buckets(self):
        eff = {"indicator": "money", "shape": "compound", "value": 10}
        self.assertAlmostEqual(at(eff, 10.0, [120])[0], 10.0 * 1.02 ** 10)

    def test_money_in_named_bucket(self):
        eff = {"indicator": "money", "shape": "compound", "value": 10, "bucket": "index"}
        self.assertAlmostEqual(at(eff, 10.0, [120])[0], 10.0 * 1.09 ** 10)

    def test_money_loss_stays_flat(self):
        eff = {"indicator": "money", "shape": "compound", "value": -10}
        self.assertEqual(at(eff, -10.0, [120]), [-10.0])

    def test_property_bucket_without_param(self):
        eff = {"indicator": "money", "shape": "compound", "value": 10, "bucket": "property"}
        with self.assertRaises(params.MissingParam) as ctx:
            compiled(eff)
        self.assertEqual(ctx.exception.keys, ["property_growth"])

    def test_property_bucket_with_empty_param(self):
        eff = {"indicator": "money", "shape": "compound", "value": 10, "bucket": "property"}
        with self.assertRaises(params.MissingParam) as ctx:
            compiled(eff, calm_params(property_growth=[]))
        self.assertEqual(ctx.exception.keys, ["property_growth"])


class RecurringTest(unittest.TestCase):
    def test_cost_accumulates_then_stops(self):
        eff = {"indicator": "time", "shape": "recurring", "months": 6, "value_per_year": -8}
        out = at(eff, -8.0, [3, 12, 120])
        self.assertAlmostEqual(out[0], -2.0)
        self.assertAlmostEqual(out[1], -4.0)
        self.assertAlmostEqual(out[2], -4.0)

    def test_runs_to_the_horizon_by_default(self):
        eff = {"indicator": "time", "shape": "recurring", "value_per_year": 6}
        self.assertAlmostEqual(at(eff, 6.0, [120])[0], 60.0)

    def test_yearly_change_rate(self):
        eff = {"indicator": "team", "shape": "recurring", "value_per_year": 12, "rate": 0.1}
        expected = sum(1.1 ** (k / 12.0) for k in range(12))
        self.assertAlmostEqual(at(eff, 12.0, [12])[0], expected)

    def test_joy_fades_over_24_months(self):
        eff = {"indicator": "joy", "shape": "recurring", "value_per_year": 12}
        out = at(eff, 12.0, [12, 24, 120])
        self.assertAlmostEqual(out[0], 9.25)
        self.assertAlmostEqual(out[1], 12.5)
        self.assertAlmostEqual(out[2], 12.5)

    def test_fade_can_be_switched_off(self):
        eff = {"indicator": "joy", "shape": "recurring", "value_per_year": 12, "fade_months": 0}
        self.assertAlmostEqual(at(eff, 12.0, [24])[0], 24.0)

    def test_saved_share_of_income_grows(self):
        eff = {"indicator": "money", "shape": "recurring", "months": 12, "value_per_year": 12}
        out = at(eff, 12.0, [12, 24], saving=0.5)
        at_12 = 6.0 + sum(0.5 * 1.02 ** ((12 - t) / 12.0) for t in range(1, 13))
        at_24 = 6.0 + sum(0.5 * 1.02 ** ((24 - t) / 12.0) for t in range(1, 13))
        self.assertAlmostEqual(out[0], at_12)
        self.assertAlmostEqual(out[1], at_24)

    def test_recurring_spending_is_face_value(self):
        eff = {"indicator": "money", "shape": "recurring", "value_per_year": -12}
        self.assertAlmostEqual(at(eff, -12.0, [120], saving=0.5)[0], -120.0)

    def test_wage_line(self):
        import math
        eff = {"indicator": "money", "shape": "recurring", "value_per_year": 12, "wage": True}
        expected = sum(1.05 ** (k / 12.0) for k in range(12))
        self.assertAlmostEqual(at(eff, 12.0, [12], wage_log=math.log(1.05))[0], expected)

    def test_wage_line_minus_inflation(self):
        import math
        eff = {"indicator": "money", "shape": "recurring", "value_per_year": 12, "wage": True}
        market = calm_market(inflation=0.02)
        expected = sum((1.05 / 1.02) ** (k / 12.0) for k in range(12))
        out = at(eff, 12.0, [12], market=market, wage_log=math.log(1.05))
        self.assertAlmostEqual(out[0], expected)


class CompileTest(unittest.TestCase):
    def test_widen_from_calibration(self):
        eff = {"indicator": "honor", "shape": "compound", "value": [2, 5, 10]}
        self.assertEqual(compiled(eff, widen={"honor": 1.5})["pts"], (0.5, 5.0, 12.5))
        self.assertEqual(compiled(eff, widen={"time": 1.5})["pts"], (2.0, 5.0, 10.0))

    def test_default_allocation_comes_from_profile(self):
        eff = {"indicator": "money", "shape": "compound", "value": 10}
        prof = profile(allocation={"rmb_deposit": 0.5, "index": 0.5, "fx_deposit": 0})
        self.assertEqual(compiled(eff, prof=prof)["alloc"], (("index", 0.5), ("rmb_deposit", 0.5)))


if __name__ == "__main__":
    unittest.main()
