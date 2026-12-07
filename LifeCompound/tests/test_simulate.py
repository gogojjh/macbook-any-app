import math
import unittest

from lifecompound import simulate
from tests.helpers import calm_params, profile

WILD = dict(fx_volatility=0.04, index_volatility=0.23, inflation=[0.0, 0.015, 0.03])


def decision(options, seed=1, runs=4000):
    return {"schema": 1, "id": "t", "title": "测试", "date": "2026-12-06", "seed": seed,
            "runs": runs, "options": options, "chosen": None, "reviews": []}


def by_name(result, name):
    return [o for o in result["options"] if o["name"] == name][0]


class DeterministicTest(unittest.TestCase):
    def setUp(self):
        self.d = decision([
            {"name": "接", "effects": [
                {"indicator": "money", "shape": "once", "value": -5},
                {"indicator": "time", "shape": "recurring", "months": 6, "value_per_year": -8},
                {"indicator": "honor", "shape": "compound", "value": 5},
            ]},
            {"name": "不接", "effects": []},
        ])

    def test_matches_hand_calculation(self):
        res = simulate.run(self.d, profile(), calm_params())
        self.assertEqual(res["months"], [12, 36, 60, 96, 120])
        self.assertEqual(res["rank_month"], 120)
        opt = by_name(res, "接")
        ten = opt["horizons"][-1]
        expected = -5.0 - 4.0 + 5.0 * 1.09 ** 10
        for key in ("mean", "median", "p10", "p90"):
            self.assertAlmostEqual(ten[key], expected)
        self.assertAlmostEqual(opt["horizons"][0]["mean"], -5.0 - 4.0 + 5.0 * 1.09)
        self.assertAlmostEqual(opt["by_indicator"]["time"], -4.0)
        self.assertAlmostEqual(opt["by_indicator"]["honor"], 5.0 * 1.09 ** 10)
        self.assertAlmostEqual(opt["effect_means"][1][0], -4.0)

    def test_ranked_by_ten_year_mean(self):
        res = simulate.run(self.d, profile(), calm_params())
        self.assertEqual(res["order"], ["接", "不接"])
        self.assertEqual(by_name(res, "接")["rank"], 1)
        self.assertEqual(res["win_prob"][0][1], 1.0)
        self.assertEqual(res["win_prob"][1][0], 0.0)

    def test_weights(self):
        prof = profile()
        prof["weights"]["time"] = 2
        prof["weights"]["honor"] = 0
        res = simulate.run(self.d, prof, calm_params())
        self.assertAlmostEqual(by_name(res, "接")["horizons"][-1]["mean"], -5.0 - 8.0)

    def test_custom_horizons(self):
        res = simulate.run(self.d, profile(horizons=[1, 2], rank_horizon=2), calm_params())
        self.assertEqual(res["months"], [12, 24])
        self.assertEqual(res["rank_month"], 24)


class RandomTest(unittest.TestCase):
    EFFECT = {"indicator": "honor", "shape": "compound", "value": [2, 5, 10], "success": 0.5}

    def test_same_seed_same_result(self):
        d = decision([{"name": "甲", "effects": [self.EFFECT]}])
        a = simulate.run(d, profile(), calm_params(**WILD))
        b = simulate.run(d, profile(), calm_params(**WILD))
        self.assertEqual(a, b)

    def test_different_seed_different_result(self):
        opts = [{"name": "甲", "effects": [self.EFFECT]}]
        a = simulate.run(decision(opts, seed=1), profile(), calm_params(**WILD))
        b = simulate.run(decision(opts, seed=2), profile(), calm_params(**WILD))
        self.assertNotEqual(a["options"][0]["horizons"], b["options"][0]["horizons"])

    def test_identical_options_win_half_the_time(self):
        d = decision([{"name": "甲", "effects": [self.EFFECT]},
                      {"name": "乙", "effects": [self.EFFECT]}], runs=20000)
        res = simulate.run(d, profile(), calm_params(**WILD))
        self.assertAlmostEqual(res["win_prob"][0][1], 0.5, delta=0.02)
        self.assertAlmostEqual(res["win_prob"][0][1] + res["win_prob"][1][0], 1.0)
        self.assertEqual(by_name(res, "甲")["dominated_by"], [])
        self.assertEqual(by_name(res, "乙")["dominated_by"], [])

    def test_options_share_one_market_path(self):
        index = {"indicator": "money", "shape": "compound", "value": 10, "bucket": "index"}
        d = decision([{"name": "甲", "effects": [index]}, {"name": "乙", "effects": [index]}])
        res = simulate.run(d, profile(), calm_params(**WILD))
        self.assertEqual(res["win_prob"][0][1], 0.5)
        self.assertEqual(by_name(res, "甲")["horizons"], by_name(res, "乙")["horizons"])
        ten = by_name(res, "甲")["horizons"][-1]
        self.assertGreater(ten["p90"], ten["p10"])
        self.assertGreater(ten["mean"], ten["median"])

    def test_mean_without_extremes(self):
        eff = {"indicator": "joy", "shape": "once", "value": 30,
               "extremes": [{"prob": 0.01, "value": -300, "note": "出事"}]}
        d = decision([{"name": "甲", "effects": [eff]}], runs=20000)
        opt = simulate.run(d, profile(), calm_params())["options"][0]
        self.assertAlmostEqual(opt["horizons"][-1]["mean"], 26.7, delta=1.0)
        self.assertAlmostEqual(opt["mean_no_extremes"], 30.0)

    def test_widen_stored_in_decision_is_used(self):
        eff = {"indicator": "honor", "shape": "once", "value": [10, 30, 50]}
        d = decision([{"name": "甲", "effects": [eff]}])
        narrow = simulate.run(d, profile(), calm_params())["options"][0]["horizons"][-1]
        d["widen"] = {"honor": 1.5}
        wide = simulate.run(d, profile(), calm_params())["options"][0]["horizons"][-1]
        self.assertAlmostEqual(narrow["p10"], 10.0, delta=1.0)
        self.assertAlmostEqual(wide["p10"], 0.0, delta=1.5)
        self.assertAlmostEqual(wide["p90"], 60.0, delta=1.5)


class DominatedTest(unittest.TestCase):
    def test_fixed_values(self):
        honor = {"indicator": "honor", "shape": "compound", "value": 5}
        cost = {"indicator": "time", "shape": "once", "value": -3}
        d = decision([{"name": "甲", "effects": [honor]}, {"name": "乙", "effects": [honor, cost]}])
        res = simulate.run(d, profile(), calm_params())
        self.assertEqual(by_name(res, "乙")["dominated_by"], ["甲"])
        self.assertEqual(by_name(res, "甲")["dominated_by"], [])

    def test_sampling_noise_does_not_hide_it(self):
        honor = {"indicator": "honor", "shape": "compound", "value": [2, 5, 10]}
        cost = {"indicator": "time", "shape": "once", "value": -3}
        d = decision([{"name": "甲", "effects": [honor]}, {"name": "乙", "effects": [honor, cost]}])
        res = simulate.run(d, profile(), calm_params())
        self.assertEqual(by_name(res, "乙")["dominated_by"], ["甲"])

    def test_identical_options_are_not_dominated(self):
        effs = [{"indicator": "honor", "shape": "compound", "value": [2, 5, 10]},
                {"indicator": "time", "shape": "recurring", "value_per_year": [-12, -8, -5]},
                {"indicator": "joy", "shape": "once", "value": [1, 3, 6]},
                {"indicator": "growth", "shape": "compound", "value": [1, 2, 4], "success": 0.7}]
        flagged = []
        for seed in range(30):
            d = decision([{"name": "甲", "effects": effs}, {"name": "乙", "effects": effs}],
                         seed=seed, runs=1000)
            res = simulate.run(d, profile(), calm_params())
            if any(o["dominated_by"] for o in res["options"]):
                flagged.append(seed)
        self.assertEqual(flagged, [])

    def test_trade_off_is_not_dominated(self):
        d = decision([
            {"name": "甲", "effects": [{"indicator": "money", "shape": "once", "value": 5}]},
            {"name": "乙", "effects": [{"indicator": "time", "shape": "once", "value": 5}]},
        ])
        res = simulate.run(d, profile(), calm_params())
        self.assertEqual(by_name(res, "甲")["dominated_by"], [])
        self.assertEqual(by_name(res, "乙")["dominated_by"], [])


class RateFloorTest(unittest.TestCase):
    """rate 的低端外推到 0% 分位时可能小于 -1，抽样要设下限。"""

    RATE = [-0.9, 0, 0.1]

    def test_low_rates_stay_real(self):
        d = decision([
            {"name": "甲", "effects": [
                {"indicator": "joy", "shape": "recurring", "value_per_year": 5, "rate": self.RATE}]},
            {"name": "乙", "effects": [
                {"indicator": "honor", "shape": "compound", "value": 5, "rate": self.RATE,
                 "start_month": 6}]},
        ], runs=2000)
        res = simulate.run(d, profile(), calm_params())
        for opt in res["options"]:
            for row in opt["horizons"]:
                for key in ("mean", "median", "p10", "p90"):
                    self.assertIsInstance(row[key], float)
                    self.assertTrue(math.isfinite(row[key]))

    def test_forecast_in_a_partial_year(self):
        d = decision([{"name": "甲", "effects": [
            {"indicator": "honor", "shape": "compound", "value": 5, "rate": self.RATE}]}], runs=2000)
        fc = simulate.effect_forecast(d, 0, profile(), calm_params(), [6])
        self.assertIsInstance(fc[0][0]["mean"], float)
        self.assertTrue(math.isfinite(fc[0][0]["mean"]))


class ForecastTest(unittest.TestCase):
    def test_per_effect_forecast(self):
        d = decision([{"name": "甲", "effects": [
            {"indicator": "time", "shape": "recurring", "value_per_year": -12},
            {"indicator": "honor", "shape": "once", "value": [10, 30, 50]},
        ]}])
        fc = simulate.effect_forecast(d, 0, profile(), calm_params(), [6, 12])
        self.assertAlmostEqual(fc[0][0]["mean"], -6.0)
        self.assertAlmostEqual(fc[0][1]["mean"], -12.0)
        self.assertAlmostEqual(fc[1][1]["median"], 30.0, delta=1.5)
        self.assertAlmostEqual(fc[1][1]["p10"], 10.0, delta=1.5)
        self.assertAlmostEqual(fc[1][1]["p90"], 50.0, delta=1.5)

    def test_month_zero(self):
        d = decision([{"name": "甲", "effects": [{"indicator": "money", "shape": "once", "value": -5}]}])
        fc = simulate.effect_forecast(d, 0, profile(), calm_params(), [0])
        self.assertEqual(fc[0][0]["mean"], -5.0)


if __name__ == "__main__":
    unittest.main()
