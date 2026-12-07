import random
import unittest

from lifecompound import sampling


def mean_of(n, fn):
    return sum(fn() for _ in range(n)) / n


class AsPointsTest(unittest.TestCase):
    def test_single_number(self):
        self.assertEqual(sampling.as_points(5), (5.0, 5.0, 5.0))
        self.assertEqual(sampling.as_points([5]), (5.0, 5.0, 5.0))

    def test_three_numbers(self):
        self.assertEqual(sampling.as_points([1, 2, 3]), (1.0, 2.0, 3.0))

    def test_wrong_count(self):
        with self.assertRaisesRegex(ValueError, "1 个数或 3 个数"):
            sampling.as_points([1, 2])

    def test_wrong_order(self):
        with self.assertRaisesRegex(ValueError, "从小到大"):
            sampling.as_points([3, 2, 1])

    def test_not_finite(self):
        for bad in (float("nan"), float("inf"), [1, 2, float("inf")], [float("-inf")]):
            with self.assertRaises(ValueError):
                sampling.as_points(bad)

    def test_not_a_number(self):
        with self.assertRaises(ValueError):
            sampling.as_points("3")
        with self.assertRaises(ValueError):
            sampling.as_points(True)


class QuantileTest(unittest.TestCase):
    def test_matches_inputs_at_10_50_90(self):
        pts = (10.0, 30.0, 50.0)
        self.assertAlmostEqual(sampling.quantile(pts, 0.1), 10.0)
        self.assertAlmostEqual(sampling.quantile(pts, 0.5), 30.0)
        self.assertAlmostEqual(sampling.quantile(pts, 0.9), 50.0)

    def test_tails_extrapolate_with_adjacent_slope(self):
        pts = (10.0, 30.0, 50.0)
        self.assertAlmostEqual(sampling.quantile(pts, 0.0), 5.0)
        self.assertAlmostEqual(sampling.quantile(pts, 1.0), 55.0)

    def test_positive_effect_never_negative(self):
        self.assertEqual(sampling.quantile((1.0, 10.0, 20.0), 0.0), 0.0)

    def test_negative_effect_never_positive(self):
        self.assertEqual(sampling.quantile((-20.0, -10.0, -1.0), 1.0), 0.0)

    def test_no_clamp_for_rates(self):
        v = sampling.quantile((1.0, 10.0, 20.0), 0.0, clamp=False)
        self.assertAlmostEqual(v, -1.25)

    def test_sample_quantiles(self):
        rng = random.Random(7)
        xs = sorted(sampling.draw(rng, (10.0, 30.0, 50.0)) for _ in range(100000))
        self.assertAlmostEqual(xs[10000], 10.0, delta=0.5)
        self.assertAlmostEqual(xs[50000], 30.0, delta=0.5)
        self.assertAlmostEqual(xs[90000], 50.0, delta=0.5)

    def test_fixed_value_uses_no_random_number(self):
        rng = random.Random(1)
        before = rng.getstate()
        self.assertEqual(sampling.draw(rng, (4.0, 4.0, 4.0)), 4.0)
        self.assertEqual(rng.getstate(), before)


class WidenTest(unittest.TestCase):
    def test_widen(self):
        self.assertEqual(sampling.widen((10.0, 30.0, 50.0), 1.5), (0.0, 30.0, 60.0))
        self.assertEqual(sampling.widen((2.0, 5.0, 10.0), 1.5), (0.5, 5.0, 12.5))

    def test_widen_keeps_sign(self):
        self.assertEqual(sampling.widen((1.0, 5.0, 10.0), 1.5)[0], 0.0)
        self.assertEqual(sampling.widen((-10.0, -5.0, -1.0), 1.5)[2], 0.0)


class EffectValueTest(unittest.TestCase):
    """规格第 3.3 节的校验算例。"""

    N = 200000
    MAIN = (10.0, 30.0, 50.0)

    def test_main_body_mean_is_30(self):
        rng = random.Random(1)
        m = mean_of(self.N, lambda: sampling.draw_effect_value(rng, self.MAIN)[0])
        self.assertAlmostEqual(m, 30.0, delta=0.2)

    def test_one_percent_bad_extreme(self):
        rng = random.Random(2)
        ex = [{"prob": 0.01, "value": -300}]
        m = mean_of(self.N, lambda: sampling.draw_effect_value(rng, self.MAIN, None, ex)[0])
        self.assertAlmostEqual(m, 26.7, delta=0.4)

    def test_five_percent_bad_extreme(self):
        rng = random.Random(3)
        ex = [{"prob": 0.05, "value": -300}]
        m = mean_of(self.N, lambda: sampling.draw_effect_value(rng, self.MAIN, None, ex)[0])
        self.assertAlmostEqual(m, 13.5, delta=0.7)

    def test_one_percent_good_extreme(self):
        rng = random.Random(4)
        ex = [{"prob": 0.01, "value": 400}]
        m = mean_of(self.N, lambda: sampling.draw_effect_value(rng, self.MAIN, None, ex)[0])
        self.assertAlmostEqual(m, 33.7, delta=0.4)

    def test_plain_value_ignores_extremes(self):
        rng = random.Random(5)
        ex = [{"prob": 0.05, "value": -300}]
        m = mean_of(self.N, lambda: sampling.draw_effect_value(rng, self.MAIN, None, ex)[1])
        self.assertAlmostEqual(m, 30.0, delta=0.2)

    def test_success_probability(self):
        rng = random.Random(6)
        m = mean_of(self.N, lambda: sampling.draw_effect_value(rng, (5.0, 5.0, 5.0), 0.8)[0])
        self.assertAlmostEqual(m, 4.0, delta=0.05)

    def test_extreme_probability_is_absolute(self):
        rng = random.Random(8)
        ex = [{"prob": 0.1, "value": 100}]
        m = mean_of(
            self.N, lambda: sampling.draw_effect_value(rng, (10.0, 10.0, 10.0), 0.5, ex)[0]
        )
        # 0.1 × 100 + 0.9 × 0.5 × 10 = 14.5
        self.assertAlmostEqual(m, 14.5, delta=0.3)


class ScriptedRng:
    """按顺序给出写好的随机数，并记下用了几个。"""

    def __init__(self, values):
        self.values = list(values)
        self.used = 0

    def random(self):
        v = self.values[self.used]
        self.used += 1
        return v


class ExtremeOrderTest(unittest.TestCase):
    EX = [{"prob": 0.1, "value": 100}, {"prob": 0.2, "value": 200}]
    MAIN = (10.0, 30.0, 50.0)

    def test_two_extremes_accumulate_in_order(self):
        # 第一个占 [0, 0.1)，第二个紧接着占 [0.1, 0.3)。
        cases = [(0.05, 100.0), (0.1, 200.0), (0.25, 200.0), (0.31, None), (0.9, None)]
        for u, expected in cases:
            x, plain = sampling.draw_effect_value(ScriptedRng([u, 0.5]), self.MAIN, None, self.EX)
            self.assertEqual(plain, 30.0)
            self.assertEqual(x, 30.0 if expected is None else expected, u)

    def test_hit_uses_as_many_random_numbers_as_miss(self):
        for success in (None, 0.5):
            counts = []
            for u in (0.05, 0.25, 0.9):
                rng = ScriptedRng([u, 0.1, 0.5])
                sampling.draw_effect_value(rng, self.MAIN, success, self.EX)
                counts.append(rng.used)
            self.assertEqual(len(set(counts)), 1, counts)


if __name__ == "__main__":
    unittest.main()
