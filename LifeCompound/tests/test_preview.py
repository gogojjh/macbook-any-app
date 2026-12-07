import unittest

from lifecompound import preview
from lifecompound.params import MissingParam
from tests.helpers import calm_params


def rows_by_bucket(result):
    return {r["bucket"]: r for r in result["rows"]}


class CalmPreviewTest(unittest.TestCase):
    """波动全部设为零，一年的收益与手算一致。"""

    def test_each_bucket_matches_hand_arithmetic(self):
        result = preview.run(calm_params(), 100000, runs=50)
        self.assertEqual([r["bucket"] for r in result["rows"]], ["rmb_deposit", "fx_deposit", "index"])
        rows = rows_by_bucket(result)
        for bucket, gain in (("rmb_deposit", 2000.0), ("fx_deposit", 4000.0), ("index", 9000.0)):
            for view in ("nominal", "real"):
                stats = rows[bucket][view]
                for key in ("mean", "median", "p10", "p90"):
                    self.assertAlmostEqual(stats[key], gain, places=6, msg=(bucket, view, key))
                self.assertEqual(stats["loss_prob"], 0.0)
        self.assertEqual(rows["rmb_deposit"]["name"], "人民币存款")
        self.assertEqual(result["amount"], 100000)
        self.assertEqual(result["runs"], 50)

    def test_inflation_only_lowers_the_real_view(self):
        result = preview.run(calm_params(inflation=0.02, rmb_deposit_rate=0.01), 100000,
                             buckets=["rmb_deposit"], runs=50)
        row = result["rows"][0]
        self.assertAlmostEqual(row["nominal"]["mean"], 1000.0, places=6)
        self.assertEqual(row["nominal"]["loss_prob"], 0.0)
        self.assertAlmostEqual(row["real"]["mean"], 100000 * (1.01 / 1.02 - 1), places=6)
        self.assertEqual(row["real"]["loss_prob"], 1.0)

    def test_rate_equal_to_inflation_is_not_a_loss(self):
        result = preview.run(calm_params(inflation=0.02, rmb_deposit_rate=0.02), 100000,
                             buckets=["rmb_deposit"], runs=50)
        self.assertEqual(result["rows"][0]["real"]["loss_prob"], 0.0)


class VolatilePreviewTest(unittest.TestCase):
    def test_index_shows_a_spread_and_a_loss_probability(self):
        result = preview.run(calm_params(index_volatility=0.2), 100000, buckets=["index"], runs=4000)
        stats = result["rows"][0]["nominal"]
        self.assertLess(stats["p10"], stats["median"])
        self.assertLess(stats["median"], stats["p90"])
        self.assertLess(stats["p10"], 0)
        self.assertAlmostEqual(stats["median"], 9000.0, delta=1500.0)
        self.assertGreater(stats["loss_prob"], 0.2)
        self.assertLess(stats["loss_prob"], 0.5)

    def test_exchange_rate_moves_foreign_buckets_but_not_rmb(self):
        rows = rows_by_bucket(preview.run(calm_params(fx_volatility=0.05), 100000, runs=4000))
        self.assertEqual(rows["rmb_deposit"]["nominal"]["p10"], rows["rmb_deposit"]["nominal"]["p90"])
        for bucket in ("fx_deposit", "index"):
            self.assertLess(rows[bucket]["nominal"]["p10"], rows[bucket]["nominal"]["p90"])
        self.assertGreater(rows["fx_deposit"]["nominal"]["loss_prob"], 0.0)

    def test_same_seed_gives_the_same_numbers(self):
        pvals = calm_params(index_volatility=0.2, fx_volatility=0.05)
        a = preview.run(pvals, 50000, runs=500, seed=7)
        b = preview.run(pvals, 50000, runs=500, seed=7)
        c = preview.run(pvals, 50000, runs=500, seed=8)
        self.assertEqual(a, b)
        self.assertNotEqual(a["rows"], c["rows"])


class NoFxViewTest(unittest.TestCase):
    """外币定存和指数多一个“不含汇率”的口径：按外币本身计的账面数。"""

    def test_only_foreign_buckets_have_it(self):
        rows = rows_by_bucket(preview.run(calm_params(property_growth=0.01), 100000, runs=20))
        self.assertNotIn("no_fx", rows["rmb_deposit"])
        self.assertNotIn("no_fx", rows["property"])
        for bucket, gain in (("fx_deposit", 4000.0), ("index", 9000.0)):
            stats = rows[bucket]["no_fx"]
            for key in ("mean", "median", "p10", "p90"):
                self.assertAlmostEqual(stats[key], gain, places=6, msg=(bucket, key))
            self.assertEqual(stats["loss_prob"], 0.0)

    def test_exchange_rate_and_inflation_do_not_touch_it(self):
        pvals = calm_params(fx_volatility=0.08, inflation=[0.0, 0.02, 0.04])
        rows = rows_by_bucket(preview.run(pvals, 100000, runs=3000))
        for bucket, gain in (("fx_deposit", 4000.0), ("index", 9000.0)):
            stats = rows[bucket]["no_fx"]
            for key in ("mean", "median", "p10", "p90"):
                self.assertAlmostEqual(stats[key], gain, places=6, msg=(bucket, key))
            self.assertEqual(stats["loss_prob"], 0.0)
            self.assertLess(rows[bucket]["nominal"]["p10"], rows[bucket]["nominal"]["p90"])
        self.assertGreater(rows["fx_deposit"]["nominal"]["loss_prob"], 0.2)

    def test_index_keeps_its_own_swings(self):
        pvals = calm_params(index_volatility=0.2, fx_volatility=0.05)
        stats = preview.run(pvals, 100000, buckets=["index"], runs=4000)["rows"][0]["no_fx"]
        self.assertLess(stats["p10"], 0)
        self.assertGreater(stats["p90"], 20000)
        self.assertGreater(stats["loss_prob"], 0.2)


class BucketChoiceTest(unittest.TestCase):
    def test_only_the_requested_buckets_in_the_requested_order(self):
        result = preview.run(calm_params(), 1000, buckets=["index", "rmb_deposit", "index"], runs=10)
        self.assertEqual([r["bucket"] for r in result["rows"]], ["index", "rmb_deposit"])

    def test_property_is_listed_only_when_its_param_exists(self):
        result = preview.run(calm_params(property_growth=0.01), 100000, runs=10)
        rows = rows_by_bucket(result)
        self.assertAlmostEqual(rows["property"]["nominal"]["mean"], 1000.0, places=6)

    def test_asking_for_property_without_its_param_fails(self):
        with self.assertRaises(MissingParam) as caught:
            preview.run(calm_params(), 100000, buckets=["property"], runs=10)
        self.assertIn("property_growth", str(caught.exception))

    def test_unknown_bucket(self):
        with self.assertRaises(ValueError):
            preview.run(calm_params(), 100000, buckets=["gold"], runs=10)

    def test_amount_must_be_a_positive_finite_number(self):
        for bad in (0, -5, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                preview.run(calm_params(), bad, runs=10)

    def test_runs_must_be_positive(self):
        with self.assertRaises(ValueError):
            preview.run(calm_params(), 1000, runs=0)


if __name__ == "__main__":
    unittest.main()
