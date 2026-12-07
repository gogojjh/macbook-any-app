import unittest

from lifecompound import validate
from tests.helpers import profile


def decision(effects=None):
    return {"schema": 1, "id": "t", "title": "测试", "date": "2026-12-06", "seed": 1,
            "options": [{"name": "接", "effects": effects or []}, {"name": "不接", "effects": []}],
            "chosen": None, "reviews": []}


def errors_for(effect):
    return validate.decision_errors(decision([effect]))


class DecisionTest(unittest.TestCase):
    def test_valid_decision_has_no_errors(self):
        d = decision([
            {"indicator": "money", "shape": "compound", "start_month": 6, "value": [3, 5, 8],
             "success": 0.8, "natural": "到手 4–10 万元", "bucket": "fx_deposit"},
            {"indicator": "time", "shape": "recurring", "months": 6, "value_per_year": [-12, -8, -5]},
            {"indicator": "honor", "shape": "compound", "value": [2, 5, 10], "rate": [0.04, 0.09, 0.12],
             "extremes": [{"prob": 0.02, "value": 60, "note": "做成代表作"}]},
            {"indicator": "joy", "shape": "recurring", "value_per_year": 2, "fade_months": 0},
            {"indicator": "money", "shape": "recurring", "value_per_year": 10, "wage": True},
        ])
        self.assertEqual(validate.decision_errors(d), [])

    def test_error_names_option_and_effect(self):
        errs = errors_for({"indicator": "fame", "shape": "once", "value": 1})
        self.assertEqual(len(errs), 1)
        self.assertTrue(errs[0].startswith("选项「接」第 1 条影响：未知指标 fame"))

    def test_missing_value_field(self):
        self.assertIn("缺少 value", errors_for({"indicator": "joy", "shape": "once"})[0])
        self.assertIn("缺少 value_per_year", errors_for({"indicator": "joy", "shape": "recurring"})[0])

    def test_wrong_value_field(self):
        errs = errors_for({"indicator": "joy", "shape": "once", "value": 1, "value_per_year": 2})
        self.assertIn("不用 value_per_year", errs[0])

    def test_unknown_shape(self):
        self.assertIn("未知形状 forever", errors_for({"indicator": "joy", "shape": "forever", "value": 1})[0])

    def test_points_out_of_order(self):
        errs = errors_for({"indicator": "joy", "shape": "once", "value": [5, 3, 8]})
        self.assertIn("低、中、高要从小到大写", errs[0])

    def test_success_out_of_range(self):
        errs = errors_for({"indicator": "joy", "shape": "once", "value": 1, "success": 1.2})
        self.assertIn("成功概率", errs[0])

    def test_extremes(self):
        base = {"indicator": "joy", "shape": "once", "value": 1}
        too_many = dict(base, extremes=[{"prob": 0.01, "value": 1}] * 3)
        self.assertIn("最多写 2 个", errors_for(too_many)[0])
        too_likely = dict(base, extremes=[{"prob": 0.6, "value": 1}, {"prob": 0.6, "value": 2}])
        self.assertIn("概率之和超过了 1", errors_for(too_likely)[0])
        no_value = dict(base, extremes=[{"prob": 0.1}])
        self.assertIn("要写概率 prob 和分值 value", errors_for(no_value)[0])
        zero = dict(base, extremes=[{"prob": 0, "value": 5}])
        self.assertIn("概率要在 0 到 1 之间", errors_for(zero)[0])

    def test_rate_rules(self):
        self.assertIn("一次性影响不能写 rate",
                      errors_for({"indicator": "joy", "shape": "once", "value": 1, "rate": 0.1})[0])
        self.assertIn("金钱的复利由资产桶决定",
                      errors_for({"indicator": "money", "shape": "compound", "value": 1, "rate": 0.1})[0])
        self.assertEqual(
            errors_for({"indicator": "money", "shape": "recurring", "value_per_year": 1, "rate": 0.03}), [])

    def test_months_bucket_fade_wage(self):
        self.assertIn("只有持续型影响才能写 months",
                      errors_for({"indicator": "joy", "shape": "once", "value": 1, "months": 3})[0])
        self.assertIn("start_month",
                      errors_for({"indicator": "joy", "shape": "once", "value": 1, "start_month": -1})[0])
        self.assertIn("只有金钱才能指定资产桶",
                      errors_for({"indicator": "joy", "shape": "once", "value": 1, "bucket": "index"})[0])
        self.assertIn("未知资产桶 gold",
                      errors_for({"indicator": "money", "shape": "compound", "value": 1, "bucket": "gold"})[0])
        self.assertIn("fade_months",
                      errors_for({"indicator": "joy", "shape": "once", "value": 1, "fade_months": 12})[0])
        self.assertIn("wage",
                      errors_for({"indicator": "joy", "shape": "recurring", "value_per_year": 1, "wage": True})[0])

    def test_structure(self):
        d = decision()
        d["options"] = d["options"][:1]
        self.assertIn("至少要有两个选项", validate.decision_errors(d)[0])
        d = decision()
        d["options"][1]["name"] = "接"
        self.assertIn("重复", validate.decision_errors(d)[0])
        d = decision()
        d["chosen"] = "再想想"
        self.assertIn("不在选项里", validate.decision_errors(d)[0])
        d = decision()
        d["date"] = "12/06"
        self.assertIn("YYYY-MM-DD", validate.decision_errors(d)[0])
        d = decision()
        del d["title"]
        self.assertIn("缺少标题", validate.decision_errors(d)[0])


class DateTest(unittest.TestCase):
    def test_only_plain_dates_pass(self):
        self.assertTrue(validate.is_date("2026-12-06"))
        for bad in ("20261206", "2026-W49-1", "2026-13-01", "2026-02-30", "2026-12-6",
                    "2026-12-06\n", "２０２６-12-06", None, 20261206, ["2026-12-06"]):
            self.assertFalse(validate.is_date(bad), bad)

    def test_decision_date(self):
        d = decision()
        d["date"] = "20261206"
        self.assertIn("YYYY-MM-DD", validate.decision_errors(d)[0])


class GapsTest(unittest.TestCase):
    def test_non_finite_numbers(self):
        nan, inf = float("nan"), float("inf")
        self.assertTrue(errors_for({"indicator": "joy", "shape": "once", "value": nan}))
        self.assertTrue(errors_for({"indicator": "joy", "shape": "once", "value": [1, 2, inf]}))
        self.assertTrue(errors_for({"indicator": "joy", "shape": "once", "value": 1, "success": nan}))
        self.assertTrue(errors_for({"indicator": "honor", "shape": "compound", "value": 1,
                                    "rate": nan}))
        self.assertTrue(errors_for({"indicator": "joy", "shape": "once", "value": 1,
                                    "extremes": [{"prob": 0.1, "value": -inf}]}))
        self.assertTrue(validate.profile_errors(profile(annual_income=inf)))
        self.assertTrue(validate.profile_errors(profile(saving_rate=nan)))

    def test_runs(self):
        for bad in (-5, 0, "100", 1.5, True):
            d = decision()
            d["runs"] = bad
            self.assertIn("runs", " ".join(validate.decision_errors(d)), bad)
        d = decision()
        d["runs"] = 100
        self.assertEqual(validate.decision_errors(d), [])

    def test_widen(self):
        for bad in ([1.5], {"fame": 1.5}, {"honor": 0}, {"honor": "1.5"}, {"honor": float("nan")}):
            d = decision()
            d["widen"] = bad
            self.assertIn("widen", " ".join(validate.decision_errors(d)), bad)
        d = decision()
        d["widen"] = {"honor": 1.5}
        self.assertEqual(validate.decision_errors(d), [])

    def test_wage(self):
        base = {"indicator": "money", "shape": "recurring", "value_per_year": 10}
        self.assertIn("wage", errors_for(dict(base, wage="no"))[0])
        self.assertEqual(errors_for(dict(base, wage=False)), [])
        self.assertIn("rate", errors_for(dict(base, wage=True, rate=0.03))[0])

    def _chosen(self, **over):
        d = decision([
            {"indicator": "money", "shape": "once", "value": 1},
            {"indicator": "joy", "shape": "once", "value": 2},
        ])
        d["chosen"] = "接"
        d["chosen_date"] = "2026-12-06"
        d["reviews"] = [{"date": "2027-03-06", "month": 3, "note": "", "items": [
            {"effect": 1, "indicator": "money", "actual": 6.0, "pred_mean": 5.1,
             "pred_median": 5.0, "pred_p10": 3.0, "pred_p90": 8.0}]}]
        d.update(over)
        return d

    def _review(self, **over):
        rec = self._chosen()["reviews"][0]
        rec.update(over)
        return self._chosen(reviews=[rec])

    def _item(self, **over):
        item = self._chosen()["reviews"][0]["items"][0]
        item.update(over)
        return self._review(items=[item])

    def test_real_review_record_is_valid(self):
        self.assertEqual(validate.decision_errors(self._chosen()), [])
        self.assertEqual(validate.decision_errors(self._chosen(chosen_date=None, reviews=None)), [])
        d = self._chosen()
        del d["chosen_date"]
        del d["reviews"]
        self.assertEqual(validate.decision_errors(d), [])
        self.assertEqual(validate.decision_errors(self._item(effect=2)), [])

    def test_chosen_date(self):
        msg = "选定日期 chosen_date 要写成 YYYY-MM-DD"
        for bad in (5, "2026-13-01", "2026/12/06", ""):
            with self.subTest(bad=bad):
                self.assertEqual(validate.decision_errors(self._chosen(chosen_date=bad)), [msg])

    def test_reviews_shape(self):
        for bad in ({}, "x", 5):
            with self.subTest(bad=bad):
                self.assertEqual(validate.decision_errors(self._chosen(reviews=bad)),
                                 ["对账记录 reviews 要是一个列表"])
        d = self._chosen()
        d["chosen"] = None
        self.assertEqual(validate.decision_errors(d), ["有对账记录时要先有 chosen"])
        self.assertEqual(validate.decision_errors(self._chosen(reviews=[5, "x"])),
                         ["第 1 次对账记录要是一个 JSON 对象", "第 2 次对账记录要是一个 JSON 对象"])

    def test_review_record_fields(self):
        cases = [
            ({"date": "2027-02-30"}, "第 1 次对账记录的 date 要写成 YYYY-MM-DD"),
            ({"date": 5}, "第 1 次对账记录的 date 要写成 YYYY-MM-DD"),
            ({"month": -1}, "第 1 次对账记录的 month 要是不小于 0 的整数"),
            ({"month": 1.5}, "第 1 次对账记录的 month 要是不小于 0 的整数"),
            ({"month": True}, "第 1 次对账记录的 month 要是不小于 0 的整数"),
            ({"note": 5}, "第 1 次对账记录的 note 要是文字"),
            ({"items": []}, "第 1 次对账记录的 items 要是非空的列表"),
            ({"items": {}}, "第 1 次对账记录的 items 要是非空的列表"),
        ]
        for over, msg in cases:
            with self.subTest(over=over):
                self.assertEqual(validate.decision_errors(self._review(**over)), [msg])
        self.assertEqual(validate.decision_errors(self._chosen(reviews=[{"foo": 1}])), [
            "第 1 次对账记录的 date 要写成 YYYY-MM-DD",
            "第 1 次对账记录的 month 要是不小于 0 的整数",
            "第 1 次对账记录的 items 要是非空的列表"])

    def test_review_items(self):
        pre = "第 1 次对账记录第 1 项"
        self.assertEqual(validate.decision_errors(self._review(items=[5])), [pre + "要是一个 JSON 对象"])
        effect_msg = pre + "的 effect 要是已选选项里影响的序号"
        for bad in (0, 3, 1.0, "1", None, True):
            with self.subTest(effect=bad):
                self.assertEqual(validate.decision_errors(self._item(effect=bad)), [effect_msg])
        for bad in ("luck", None):
            with self.subTest(indicator=bad):
                self.assertEqual(validate.decision_errors(self._item(indicator=bad)),
                                 [pre + "的 indicator 不是八个指标之一"])
        for field in ("actual", "pred_mean", "pred_median", "pred_p10", "pred_p90"):
            for bad in ("1", None, float("nan"), float("inf"), True):
                with self.subTest(field=field, bad=bad):
                    self.assertEqual(validate.decision_errors(self._item(**{field: bad})),
                                     [pre + "的 %s 要是一个数" % field])
        item = self._chosen()["reviews"][0]["items"][0]
        del item["actual"]
        item["pred_p10"] = "x"
        self.assertEqual(validate.decision_errors(self._review(items=[item])),
                         [pre + "的 actual 要是一个数", pre + "的 pred_p10 要是一个数"])

    def test_review_item_second_record_numbering(self):
        rec = self._chosen()["reviews"][0]
        bad = dict(rec, items=[rec["items"][0], 7])
        errs = validate.decision_errors(self._chosen(reviews=[rec, bad]))
        self.assertEqual(errs, ["第 2 次对账记录第 2 项要是一个 JSON 对象"])

    def test_review_effect_range_with_odd_options(self):
        # 选项里混着不是对象的元素时，已选选项合法与否都不能抛异常
        d = self._chosen()
        d["options"].append(5)
        errs = validate.decision_errors(d)
        self.assertEqual(errs, ["第 3 个选项缺少名称 name"])
        d = self._chosen(chosen="不接")
        errs = validate.decision_errors(d)
        self.assertEqual(errs, ["第 1 次对账记录第 1 项的 effect 要是已选选项里影响的序号"])
        d = self._chosen(chosen="不存在")
        errs = validate.decision_errors(d)
        self.assertEqual(errs, ["chosen 写的「不存在」不在选项里"])

    def test_name_with_spaces(self):
        d = decision()
        d["options"][1]["name"] = "接 "
        self.assertIn("前后不能有空格", validate.decision_errors(d)[0])

    def test_rank_horizon(self):
        for bad in ("10", 0, -1, None, float("nan")):
            self.assertIn("rank_horizon", " ".join(validate.profile_errors(profile(rank_horizon=bad))))
        p = profile()
        del p["rank_horizon"]
        self.assertEqual(validate.profile_errors(p), [])
        self.assertEqual(validate.profile_errors(
            profile(horizons=[1, 2.5, 10], rank_horizon=2.5)), [])

    def test_rank_horizon_must_be_one_of_horizons(self):
        msg = "排名时点 rank_horizon（不写就是 10）要是 horizons 里的一个年数"
        p = profile(horizons=[1, 3, 5])
        del p["rank_horizon"]
        self.assertEqual(validate.profile_errors(p), [msg])
        self.assertEqual(validate.profile_errors(profile(horizons=[1, 3, 5], rank_horizon=5)), [])
        self.assertEqual(validate.profile_errors(
            profile(horizons=[1, 3, 5, 8, 10], rank_horizon=7)), [msg])
        # rank_horizon 本身不合法时只报原来那一条
        errs = validate.profile_errors(profile(rank_horizon=-1))
        self.assertEqual(errs, ["排名时点 rank_horizon 要是大于 0 的年数"])


class ProfileTest(unittest.TestCase):
    def test_valid_profile(self):
        self.assertEqual(validate.profile_errors(profile()), [])

    def test_empty_template_lists_what_to_fill(self):
        errs = validate.profile_errors(profile(birth_year=None, annual_income=None,
                                               base_year=None, allocation={}))
        self.assertEqual(errs, ["还没填出生年 birth_year", "还没填年收入 annual_income",
                                "还没填基准年 base_year", "还没填资产配置比例 allocation"])

    def test_allocation_must_sum_to_one(self):
        errs = validate.profile_errors(profile(allocation={"fx_deposit": 0.5, "index": 0.3}))
        self.assertEqual(errs, ["资产配置比例之和要等于 1"])

    def test_other_fields(self):
        self.assertIn("未知资产桶", validate.profile_errors(profile(allocation={"gold": 1.0}))[0])
        self.assertIn("cadence", validate.profile_errors(profile(cadence="week"))[0])
        self.assertIn("saving_rate", validate.profile_errors(profile(saving_rate=1.5))[0])
        self.assertIn("horizons", validate.profile_errors(profile(horizons=[]))[0])
        self.assertIn("weights", validate.profile_errors(profile(weights={"fame": 1}))[0])


def entry(value, **over):
    e = {"value": value, "unit": "", "source": "甲", "checked": "2026-12-06",
         "valid_days": 30, "note": "", "history": []}
    e.update(over)
    return e


def pdoc(**table):
    return {"schema": 1, "params": dict({"inflation": entry([0.0, 0.015, 0.03])}, **table)}


class ParamValueTest(unittest.TestCase):
    def assertOk(self, key, value):
        self.assertEqual(validate.param_value_errors(key, value), [], (key, value))

    def assertBad(self, key, value):
        self.assertTrue(validate.param_value_errors(key, value), (key, value))

    def test_non_finite_anywhere(self):
        nan, inf = float("nan"), float("inf")
        for key in ("inflation", "rmb_deposit_rate", "plan_15_5", "my_own_key", "rate.honor"):
            for bad in (nan, inf, -inf, [0.0, nan, 0.1], {"a": [1, {"b": inf}]}):
                self.assertBad(key, bad)
        self.assertIn("NaN", validate.param_value_errors("plan_15_5", {"a": [nan]})[0])

    def test_points_keys(self):
        for key in ("inflation", "fx_deposit_rate_long", "property_growth", "rate.honor", "rate.joy"):
            for good in (0.02, -0.01, [0.02], [0.0, 0.01, 0.02]):
                self.assertOk(key, good)
            for bad in ("abc", [0.03, 0.01, 0.02], [0.01, 0.02], True, {"a": 1}, ["0.01"]):
                self.assertBad(key, bad)
        for key in ("inflation", "fx_deposit_rate_long"):
            self.assertBad(key, None)
            self.assertBad(key, [])
        self.assertOk("property_growth", None)
        self.assertOk("property_growth", [])
        # rate.<指标> 为 null 时代码当作没写，空列表会让 as_points 报错
        self.assertOk("rate.honor", None)
        self.assertBad("rate.honor", [])

    def test_log_keys(self):
        for key in ("rmb_deposit_rate", "fx_deposit_rate_now", "index_center", "wage_growth"):
            for good in (0.0125, 0, -0.5):
                self.assertOk(key, good)
            for bad in (-1, -1.5, [0.01], "5%", True, []):
                self.assertBad(key, bad)
        for key in ("rmb_deposit_rate", "fx_deposit_rate_now", "index_center"):
            self.assertBad(key, None)
        self.assertOk("wage_growth", None)
        self.assertIn("wage_growth", " ".join(validate.params_errors(pdoc(wage_growth=entry("5%")))))

    def test_volatility_keys(self):
        for key in ("fx_volatility", "index_volatility"):
            self.assertOk(key, 0)
            self.assertOk(key, 0.23)
            for bad in (-0.1, None, "0.2", [0.2], False):
                self.assertBad(key, bad)

    def test_index_returns(self):
        for good in ([], [0.1, -0.4, 0.2], None):
            self.assertOk("index_returns", good)
        for bad in (0.1, [0.1, -1], [0.1, "x"], [True], {"a": 0.1}):
            self.assertBad("index_returns", bad)

    def test_joy_fade_months(self):
        # 0 在 effects.compile_effect 里等同于不消退，和影响里写 fade_months 为 0 一致
        for good in (None, 24, 6.5, 0):
            self.assertOk("joy_fade_months", good)
        for bad in (-3, "24", [24], True):
            self.assertBad("joy_fade_months", bad)

    def test_reference_keys_take_any_finite_json(self):
        for key in ("plan_15_5", "age_windows", "retirement_age", "my_own_key"):
            for good in (None, [], "文字", {"male": 63}, [{"name": "x", "max_age": 35}], True):
                self.assertOk(key, good)


class ParamsDocTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate.params_errors(pdoc()), [])
        self.assertEqual(validate.params_errors({"params": {}}), [])

    def test_structure(self):
        self.assertIn("params.json", validate.params_errors([])[0])
        self.assertIn("params", validate.params_errors({"params": []})[0])
        self.assertIn("params", validate.params_errors({})[0])

    def test_each_entry_names_the_param(self):
        cases = [
            ("inflation", "abc"),
            ("rmb_deposit_rate", ["a"]),
        ]
        for key, value in cases:
            errs = validate.params_errors(pdoc(**{key: entry(value)}))
            self.assertTrue(errs and all(key in e for e in errs), errs)
        bad_entries = {
            "x1": "不是对象",
            "x2": {"checked": "2026-12-06", "valid_days": 30, "source": ""},
            "x3": entry(1, checked="yy"),
            "x4": entry(1, valid_days="30"),
            "x5": entry(1, valid_days=0),
            "x6": entry(1, source=None),
            "x7": entry(1, history="无"),
            "x8": entry(1, valid_days=True),
        }
        for key, e in bad_entries.items():
            errs = validate.params_errors(pdoc(**{key: e}))
            self.assertTrue(errs and all(key in x for x in errs), (key, errs))
        missing = entry(1)
        del missing["checked"]
        self.assertIn("checked", validate.params_errors(pdoc(x=missing))[0])
        no_history = entry(1)
        del no_history["history"]
        self.assertEqual(validate.params_errors(pdoc(x=no_history)), [])

    def test_default_params_pass(self):
        import json
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "defaults", "params.default.json"), encoding="utf-8") as f:
            self.assertEqual(validate.params_errors(json.load(f)), [])


class NotesTest(unittest.TestCase):
    def test_notes_must_be_list_of_strings(self):
        for bad in ("一句话", [1], ["a", None], {"a": "b"}):
            d = decision()
            d["options"][0]["notes"] = bad
            self.assertIn("notes", " ".join(validate.decision_errors(d)), bad)
        for good in (["一句话"], [], None):
            d = decision()
            d["options"][0]["notes"] = good
            self.assertEqual(validate.decision_errors(d), [], good)


if __name__ == "__main__":
    unittest.main()
