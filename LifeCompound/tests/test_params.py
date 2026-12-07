import unittest

from lifecompound import params


def doc():
    return {
        "schema": 1,
        "params": {
            "rmb_deposit_rate": {"value": 0.0125, "unit": "年率", "source": "甲", "checked": "2026-12-06",
                                 "valid_days": 30, "note": "", "history": []},
            "wage_growth": {"value": 0.05, "unit": "年率", "source": "乙", "checked": "2026-12-06",
                            "valid_days": 365, "note": "", "history": []},
            "index_returns": {"value": [], "unit": "", "source": "丙", "checked": "2026-12-06",
                              "valid_days": 90, "note": "", "history": []},
        },
    }


class ParamsTest(unittest.TestCase):
    def test_values(self):
        self.assertEqual(params.values(doc())["wage_growth"], 0.05)

    def test_not_stale_on_last_valid_day(self):
        self.assertEqual(params.stale(doc(), "2027-01-05"), [])

    def test_stale_after_valid_days(self):
        out = params.stale(doc(), "2027-01-06")
        self.assertEqual([s["key"] for s in out], ["rmb_deposit_rate"])
        self.assertEqual(out[0]["age_days"], 31)

    def test_unfilled(self):
        self.assertEqual(params.unfilled(doc()), ["index_returns"])

    def test_set_value_moves_old_value_to_history(self):
        d = doc()
        params.set_value(d, "rmb_deposit_rate", 0.011, "新来源", "2027-01-10")
        p = d["params"]["rmb_deposit_rate"]
        self.assertEqual(p["value"], 0.011)
        self.assertEqual(p["checked"], "2027-01-10")
        self.assertEqual(p["valid_days"], 30)
        self.assertEqual(p["history"], [{"value": 0.0125, "source": "甲", "checked": "2026-12-06"}])
        self.assertEqual(params.stale(d, "2027-01-11"), [])

    def test_new_param_needs_valid_days(self):
        d = doc()
        with self.assertRaisesRegex(ValueError, "有效天数"):
            params.set_value(d, "property_growth", [0.0, 0.02, 0.04], "某市统计局", "2027-01-10")
        params.set_value(d, "property_growth", [0.0, 0.02, 0.04], "某市统计局", "2027-01-10",
                         valid_days=90)
        self.assertEqual(d["params"]["property_growth"]["history"], [])

    def test_set_value_old_entry_missing_source_or_checked(self):
        # 旧条目缺 source 或 checked 时不报错，历史里只记有的字段
        d = doc()
        del d["params"]["rmb_deposit_rate"]["source"]
        del d["params"]["wage_growth"]["checked"]
        params.set_value(d, "rmb_deposit_rate", 0.011, "新来源", "2027-01-10")
        params.set_value(d, "wage_growth", 0.04, "新来源", "2027-01-10")
        self.assertEqual(d["params"]["rmb_deposit_rate"]["history"],
                         [{"value": 0.0125, "checked": "2026-12-06"}])
        self.assertEqual(d["params"]["wage_growth"]["history"], [{"value": 0.05, "source": "乙"}])
        self.assertEqual(d["params"]["rmb_deposit_rate"]["source"], "新来源")
        self.assertEqual(d["params"]["wage_growth"]["checked"], "2027-01-10")

    def test_set_value_old_entry_missing_value(self):
        d = doc()
        del d["params"]["rmb_deposit_rate"]["value"]
        params.set_value(d, "rmb_deposit_rate", 0.011, "新来源", "2027-01-10")
        self.assertEqual(d["params"]["rmb_deposit_rate"]["history"],
                         [{"source": "甲", "checked": "2026-12-06"}])

    def test_set_value_replaces_entry_that_is_not_an_object(self):
        # 旧条目不是对象时按新参数处理，要给有效天数
        d = doc()
        d["params"]["rmb_deposit_rate"] = "坏了"
        with self.assertRaisesRegex(ValueError, "有效天数"):
            params.set_value(d, "rmb_deposit_rate", 0.011, "新来源", "2027-01-10")
        params.set_value(d, "rmb_deposit_rate", 0.011, "新来源", "2027-01-10", valid_days=30)
        self.assertEqual(d["params"]["rmb_deposit_rate"]["history"], [])

    def test_require_lists_missing_names(self):
        with self.assertRaises(params.MissingParam) as ctx:
            params.require({"a": 1, "b": None}, ["a", "b", "c"])
        self.assertEqual(ctx.exception.keys, ["b", "c"])
        self.assertIn("b、c", str(ctx.exception))

    def test_empty_list_counts_as_missing(self):
        with self.assertRaises(params.MissingParam) as ctx:
            params.require({"a": [], "b": [0.1]}, ["a", "b"])
        self.assertEqual(ctx.exception.keys, ["a"])
        self.assertTrue(params.is_empty([]))
        self.assertTrue(params.is_empty(None))
        self.assertFalse(params.is_empty(0))


if __name__ == "__main__":
    unittest.main()
