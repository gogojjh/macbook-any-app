import math
import random
import unittest

from lifecompound import money, params
from tests.helpers import calm_market, calm_params

RMB = (("rmb_deposit", 1.0),)
FX = (("fx_deposit", 1.0),)
INDEX = (("index", 1.0),)


class CalmMarketTest(unittest.TestCase):
    """波动全部设为零，各桶与手算一致。"""

    def test_rmb_deposit(self):
        self.assertAlmostEqual(calm_market().growth(RMB, 0, 120), 1.02 ** 10)

    def test_fx_deposit_first_year_then_long_run(self):
        self.assertAlmostEqual(calm_market().growth(FX, 0, 120), 1.04 * 1.03 ** 9)

    def test_index_centre(self):
        self.assertAlmostEqual(calm_market().growth(INDEX, 0, 120), 1.09 ** 10)

    def test_inflation_alone(self):
        m = calm_market(inflation=0.02, rmb_deposit_rate=0.0)
        self.assertAlmostEqual(m.inflation, 0.02)
        self.assertAlmostEqual(m.growth(RMB, 0, 120), 1.02 ** -10)

    def test_mixed_allocation(self):
        alloc = (("rmb_deposit", 0.5), ("index", 0.5))
        self.assertAlmostEqual(calm_market().growth(alloc, 0, 120),
                               0.5 * 1.02 ** 10 + 0.5 * 1.09 ** 10)

    def test_within_year_and_from_later_start(self):
        m = calm_market()
        self.assertAlmostEqual(m.growth(RMB, 0, 6), 1.02 ** 0.5)
        self.assertAlmostEqual(m.growth(RMB, 6, 30), 1.02 ** 2)

    def test_property_needs_its_own_param(self):
        m = calm_market(property_growth=0.03)
        self.assertAlmostEqual(m.growth((("property", 1.0),), 0, 120), 1.03 ** 10)

    def test_empty_property_growth_counts_as_unfilled(self):
        prep = money.prepare(calm_params(property_growth=[]), 10)
        self.assertIsNone(prep["property"])
        self.assertIsNone(prep["index_logs"])
        self.assertAlmostEqual(money.Market(random.Random(1), prep).growth(RMB, 0, 120), 1.02 ** 10)

    def test_empty_base_param_is_named(self):
        with self.assertRaises(params.MissingParam) as ctx:
            money.prepare(calm_params(inflation=[]), 10)
        self.assertEqual(ctx.exception.keys, ["inflation"])

    def test_missing_base_param(self):
        p = calm_params()
        del p["fx_volatility"]
        with self.assertRaises(params.MissingParam) as ctx:
            money.prepare(p, 10)
        self.assertEqual(ctx.exception.keys, ["fx_volatility"])


class RandomMarketTest(unittest.TestCase):
    def test_same_seed_same_path(self):
        prep = money.prepare(calm_params(fx_volatility=0.04, index_volatility=0.23,
                                         inflation=[0.0, 0.015, 0.03]), 10)
        a = money.Market(random.Random("s"), prep)
        b = money.Market(random.Random("s"), prep)
        self.assertEqual(a.levels("index"), b.levels("index"))
        self.assertEqual(a.inflation, b.inflation)

    def test_fx_alone_has_no_drift(self):
        prep = money.prepare(calm_params(fx_volatility=0.04, fx_deposit_rate_now=0.0), 1)
        rng = random.Random(11)
        n = 20000
        mean = sum(money.Market(rng, prep).levels("fx_deposit")[12] for _ in range(n)) / n
        self.assertAlmostEqual(mean, 1.0, delta=0.002)

    def test_bootstrap_is_recentred_and_keeps_shape(self):
        returns = [0.5, -0.3, 0.2, 0.1, -0.1]
        prep = money.prepare(calm_params(index_returns=returns), 1)
        rng = random.Random(12)
        n = 20000
        logs = [math.log(money.Market(rng, prep).levels("index")[12]) for _ in range(n)]
        self.assertAlmostEqual(sum(logs) / n, math.log(1.09), delta=0.01)
        raw = [math.log(1 + r) for r in returns]
        self.assertAlmostEqual(max(logs) - min(logs), max(raw) - min(raw), places=9)

    def test_short_series_falls_back_to_lognormal(self):
        prep = money.prepare(calm_params(index_returns=[0.5, -0.3], index_volatility=0.23), 1)
        self.assertIsNone(prep["index_logs"])
        rng = random.Random(13)
        n = 20000
        logs = [math.log(money.Market(rng, prep).levels("index")[12]) for _ in range(n)]
        mean = sum(logs) / n
        sd = math.sqrt(sum((x - mean) ** 2 for x in logs) / n)
        self.assertAlmostEqual(mean, math.log(1.09), delta=0.01)
        self.assertAlmostEqual(sd, 0.23, delta=0.01)


if __name__ == "__main__":
    unittest.main()
