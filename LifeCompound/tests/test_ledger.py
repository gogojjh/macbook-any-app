import json
import os
import tempfile
import unittest

from lifecompound import ledger
from tests.helpers import calm_params, profile


def side_project(date="2026-01-15"):
    return {"schema": 1, "id": "side", "title": "接不接横向", "date": date, "seed": 7,
            "options": [
                {"name": "接", "effects": [
                    {"indicator": "money", "shape": "once", "value": -5},
                    {"indicator": "time", "shape": "recurring", "value_per_year": -12},
                    {"indicator": "honor", "shape": "compound", "value": 5},
                ]},
                {"name": "不接", "effects": [{"indicator": "joy", "shape": "once", "value": 2}]},
            ],
            "chosen": None, "reviews": []}


def trip(date="2026-03-01"):
    return {"schema": 1, "id": "trip", "title": "去不去旅游", "date": date, "seed": 8,
            "options": [
                {"name": "去", "effects": [{"indicator": "joy", "shape": "once", "value": 3}]},
                {"name": "不去", "effects": []},
            ],
            "chosen": None, "reviews": []}


def review_item(indicator, actual, median, p10, p90):
    return {"effect": 1, "indicator": indicator, "actual": actual, "pred_mean": median,
            "pred_median": median, "pred_p10": p10, "pred_p90": p90}


class UnsavableCharTest(unittest.TestCase):
    def test_load_rejects_lone_surrogate(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ('{"title": "\\ud800"}', '["\\ud800"]'):
                path = os.path.join(d, "bad.json")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                with self.assertRaises(ledger.LedgerError) as ctx:
                    ledger.load(path)
                self.assertIn("保存不了的字符", str(ctx.exception))


class DatesTest(unittest.TestCase):
    def test_months_between(self):
        self.assertEqual(ledger.months_between("2026-01-15", "2026-01-15"), 0)
        self.assertEqual(ledger.months_between("2026-01-15", "2026-02-14"), 0)
        self.assertEqual(ledger.months_between("2026-01-15", "2026-02-15"), 1)
        self.assertEqual(ledger.months_between("2026-01-15", "2027-01-15"), 12)
        self.assertEqual(ledger.months_between("2026-01-31", "2026-03-01"), 1)
        self.assertEqual(ledger.months_between("2026-05-01", "2026-01-01"), 0)


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        os.makedirs(ledger.decisions_dir(self.home))

    def tearDown(self):
        self.tmp.cleanup()

    def test_home_follows_environment(self):
        old = os.environ.get("LIFECOMPOUND_HOME")
        os.environ["LIFECOMPOUND_HOME"] = "/somewhere/else"
        try:
            self.assertEqual(ledger.home(), "/somewhere/else")
            del os.environ["LIFECOMPOUND_HOME"]
            self.assertTrue(ledger.home().endswith(os.path.join("Documents", "LifeCompound")))
        finally:
            if old is not None:
                os.environ["LIFECOMPOUND_HOME"] = old

    def test_write_then_load(self):
        path = os.path.join(self.home, "x.json")
        ledger.write_json(path, {"schema": 1, "title": "中文"})
        self.assertEqual(ledger.load(path), {"schema": 1, "title": "中文"})
        self.assertFalse(os.path.exists(path + ".tmp"))
        with open(path, encoding="utf-8") as f:
            self.assertIn("中文", f.read())

    def test_newer_schema_is_refused(self):
        path = os.path.join(self.home, "x.json")
        ledger.write_json(path, {"schema": 2})
        with self.assertRaises(ledger.LedgerError) as ctx:
            ledger.load(path)
        self.assertIn("请先升级", str(ctx.exception))

    def test_missing_and_broken_files(self):
        with self.assertRaises(ledger.LedgerError) as ctx:
            ledger.load(os.path.join(self.home, "none.json"))
        self.assertIn("找不到文件", str(ctx.exception))
        path = os.path.join(self.home, "bad.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{")
        with self.assertRaises(ledger.LedgerError) as ctx:
            ledger.load(path)
        self.assertIn("不是合法的 JSON", str(ctx.exception))

    def test_schema_must_be_a_whole_number(self):
        path = os.path.join(self.home, "x.json")
        ledger.write_json(path, {"schema": "1"})
        with self.assertRaises(ledger.LedgerError) as ctx:
            ledger.load(path)
        self.assertIn(path, str(ctx.exception))
        self.assertIn("schema", str(ctx.exception))

    def test_decision_file_must_be_an_object(self):
        base = ledger.decisions_dir(self.home)
        bad = os.path.join(base, "c-bad.json")
        ledger.write_json(bad, [1, 2])
        with self.assertRaises(ledger.LedgerError) as ctx:
            ledger.list_decisions(self.home)
        self.assertIn(bad, str(ctx.exception))

    def test_null_date_does_not_break_sorting(self):
        base = ledger.decisions_dir(self.home)
        undated = dict(trip(), id="undated", date=None)
        ledger.write_json(os.path.join(base, "a-undated.json"), undated)
        ledger.write_json(os.path.join(base, "b-side.json"), side_project())
        listed = ledger.list_decisions(self.home)
        self.assertEqual([d["id"] for _, d in listed], ["undated", "side"])

    def test_broken_snapshot_line_names_file_and_line(self):
        path = ledger.snapshots_path(self.home)
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"date": "2026-01-01", "total": 1.0, "by_indicator": {}}\n{oops\n')
        with self.assertRaises(ledger.LedgerError) as ctx:
            ledger.read_snapshots(self.home)
        self.assertIn(path, str(ctx.exception))
        self.assertIn("第 2 行", str(ctx.exception))

    def test_snapshot_with_bad_date_or_total_is_rejected(self):
        path = ledger.snapshots_path(self.home)
        bad_lines = [
            '{"total": 1}',
            '{"date": 20260101, "total": 1}',
            '{"date": "2026-13-01", "total": 1}',
            '{"date": "2026-01-01"}',
            '{"date": "2026-01-01", "total": "x"}',
            '{"date": "2026-01-01", "total": true}',
            '{"date": "2026-01-01", "total": NaN}',
        ]
        for line in bad_lines:
            with self.subTest(line=line):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(line + "\n")
                with self.assertRaises(ledger.LedgerError) as ctx:
                    ledger.read_snapshots(self.home)
                self.assertIn(path, str(ctx.exception))
                self.assertIn("第 1 行", str(ctx.exception))

    def test_write_text_with_unencodable_text_leaves_nothing_behind(self):
        path = os.path.join(self.home, "x.txt")
        with self.assertRaises(ledger.LedgerError):
            ledger.write_text(path, "坏\ud800字")
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.exists(path + ".tmp"))

    def test_list_and_resolve_decisions(self):
        base = ledger.decisions_dir(self.home)
        ledger.write_json(os.path.join(base, "b-trip.json"), trip())
        ledger.write_json(os.path.join(base, "a-side.json"), side_project())
        listed = ledger.list_decisions(self.home)
        self.assertEqual([d["id"] for _, d in listed], ["side", "trip"])
        self.assertEqual(ledger.resolve_decision(self.home, "b-trip"), os.path.join(base, "b-trip.json"))
        self.assertEqual(ledger.resolve_decision(self.home, "b-trip.json"), os.path.join(base, "b-trip.json"))
        full = os.path.join(base, "a-side.json")
        self.assertEqual(ledger.resolve_decision(self.home, full), full)
        with self.assertRaises(ledger.LedgerError):
            ledger.resolve_decision(self.home, "nothing")

    def test_snapshot_same_day_is_replaced(self):
        zero = dict.fromkeys(("health", "money"), 0.0)
        ledger.write_snapshot(self.home, {"today": "2026-02-01", "total": 1.0, "by_indicator": zero})
        ledger.write_snapshot(self.home, {"today": "2026-01-01", "total": 0.5, "by_indicator": zero})
        ledger.write_snapshot(self.home, {"today": "2026-02-01", "total": 2.0, "by_indicator": zero})
        snaps = ledger.read_snapshots(self.home)
        self.assertEqual([(s["date"], s["total"]) for s in snaps],
                         [("2026-01-01", 0.5), ("2026-02-01", 2.0)])
        with open(ledger.snapshots_path(self.home), encoding="utf-8") as f:
            self.assertEqual(len([json.loads(line) for line in f]), 2)


class ChooseTest(unittest.TestCase):
    def test_choose_records_name_and_date(self):
        d = side_project()
        ledger.choose(d, "接", "2026-01-16")
        self.assertEqual((d["chosen"], d["chosen_date"]), ("接", "2026-01-16"))

    def test_unknown_option(self):
        with self.assertRaises(ledger.LedgerError) as ctx:
            ledger.choose(side_project(), "再想想", "2026-01-16")
        self.assertIn("可选的有：接、不接", str(ctx.exception))

    def test_cannot_switch_after_review(self):
        d = side_project()
        ledger.choose(d, "接", "2026-01-16")
        ledger.add_review(d, profile(), calm_params(), "2026-07-15", {2: -4})
        with self.assertRaises(ledger.LedgerError):
            ledger.choose(d, "不接", "2026-07-16")


class TotalTest(unittest.TestCase):
    def setUp(self):
        self.side = side_project()
        ledger.choose(self.side, "接", "2026-01-15")
        self.trip = trip()
        ledger.choose(self.trip, "去", "2026-03-01")

    def test_value_without_review_is_the_forecast(self):
        row = ledger.decision_value(self.side, profile(), calm_params(), "2027-01-15")
        self.assertEqual(row["month"], 12)
        self.assertAlmostEqual(row["by_indicator"]["money"], -5.0)
        self.assertAlmostEqual(row["by_indicator"]["time"], -12.0)
        self.assertAlmostEqual(row["by_indicator"]["honor"], 5.0 * 1.09)
        self.assertAlmostEqual(row["value"], -5.0 - 12.0 + 5.45)
        self.assertEqual(row["not_taken"], [{"name": "不接", "value": 2.0}])

    def test_total_is_the_sum_of_decisions(self):
        res = ledger.total([self.side, self.trip, trip("2026-04-01")], profile(), calm_params(), "2027-01-15")
        self.assertEqual(len(res["decisions"]), 2)
        self.assertAlmostEqual(res["total"], sum(r["value"] for r in res["decisions"]))
        self.assertAlmostEqual(res["total"], (-5.0 - 12.0 + 5.45) + 3.0)
        self.assertAlmostEqual(res["total"], sum(res["by_indicator"].values()))
        self.assertAlmostEqual(res["by_indicator"]["joy"], 3.0)
        self.assertEqual(res["pending"], ["去不去旅游"])

    def test_weights_apply(self):
        prof = profile()
        prof["weights"]["time"] = 0.5
        row = ledger.decision_value(self.side, prof, calm_params(), "2027-01-15")
        self.assertAlmostEqual(row["by_indicator"]["time"], -6.0)

    def test_review_replaces_the_past(self):
        preview = ledger.review_preview(self.side, profile(), calm_params(), "2026-07-15")
        self.assertEqual([r["effect"] for r in preview], [1, 2, 3])
        self.assertAlmostEqual(preview[1]["mean"], -6.0)
        record = ledger.add_review(self.side, profile(), calm_params(), "2026-07-15",
                                   {2: -4, 3: 8}, note="比预想的省时间")
        self.assertEqual(record["month"], 6)
        self.assertEqual([i["effect"] for i in record["items"]], [2, 3])
        self.assertAlmostEqual(record["items"][0]["pred_median"], -6.0)
        # 对账当天：对过账的用实际值，没对的用预测。
        same_day = ledger.decision_value(self.side, profile(), calm_params(), "2026-07-15")
        self.assertAlmostEqual(same_day["by_indicator"]["time"], -4.0)
        self.assertAlmostEqual(same_day["by_indicator"]["honor"], 8.0)
        self.assertAlmostEqual(same_day["by_indicator"]["money"], -5.0)
        # 半年后：持续型是实际值加上对账之后那一段的预测增量，复利型按预测的增长比例继续。
        later = ledger.decision_value(self.side, profile(), calm_params(), "2027-01-15")
        self.assertAlmostEqual(later["by_indicator"]["time"], -4.0 - 6.0)
        self.assertAlmostEqual(later["by_indicator"]["honor"], 8.0 * 1.09 ** 0.5)
        self.assertEqual(later["reviews"], 1)

    def test_compound_reviewed_as_zero_stays_zero(self):
        d = side_project()
        d["options"][0]["effects"][2]["success"] = 0.5
        ledger.choose(d, "接", "2026-01-15")
        ledger.add_review(d, profile(), calm_params(), "2026-07-15", {3: 0})
        for today in ("2027-01-15", "2036-01-15"):
            row = ledger.decision_value(d, profile(), calm_params(), today)
            self.assertAlmostEqual(row["by_indicator"]["honor"], 0.0)

    def test_compound_keeps_the_reviewed_ratio(self):
        # 预测在第 6 个月是 5 × 1.09^0.5，实际是它的两倍，之后也按两倍增长。
        ledger.add_review(self.side, profile(), calm_params(), "2026-07-15",
                          {3: 2 * 5.0 * 1.09 ** 0.5})
        row = ledger.decision_value(self.side, profile(), calm_params(), "2031-01-15")
        self.assertAlmostEqual(row["by_indicator"]["honor"], 2 * 5.0 * 1.09 ** 5)

    def test_compound_not_started_falls_back_to_adding(self):
        d = side_project()
        d["options"][0]["effects"][2]["start_month"] = 12
        ledger.choose(d, "接", "2026-01-15")
        ledger.add_review(d, profile(), calm_params(), "2026-07-15", {3: 1})
        row = ledger.decision_value(d, profile(), calm_params(), "2028-01-15")
        self.assertAlmostEqual(row["by_indicator"]["honor"], 1.0 + 5.0 * 1.09)

    def test_same_day_reviews_are_merged(self):
        ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {1: -6, 2: -4},
                          note="第一次")
        record = ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {2: -5, 3: 8})
        self.assertEqual(len(self.side["reviews"]), 1)
        self.assertEqual([(i["effect"], i["actual"]) for i in record["items"]],
                         [(1, -6.0), (2, -5.0), (3, 8.0)])
        self.assertEqual(record["note"], "第一次")
        self.assertEqual(self.side["reviews"][0], record)
        ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {1: -7}, note="第三次")
        self.assertEqual(self.side["reviews"][0]["note"], "第三次")
        self.assertEqual([i["actual"] for i in self.side["reviews"][0]["items"]], [-7.0, -5.0, 8.0])

    def test_latest_review_wins_and_same_day_is_replaced(self):
        ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {2: -4})
        ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {2: -5})
        self.assertEqual(len(self.side["reviews"]), 1)
        ledger.add_review(self.side, profile(), calm_params(), "2027-01-15", {2: -9})
        row = ledger.decision_value(self.side, profile(), calm_params(), "2027-01-15")
        self.assertAlmostEqual(row["by_indicator"]["time"], -9.0)

    def test_reviews_after_the_asked_date_are_ignored(self):
        ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {2: -4})
        ledger.add_review(self.side, profile(), calm_params(), "2027-01-15", {2: -9})
        row = ledger.decision_value(self.side, profile(), calm_params(), "2026-07-15")
        self.assertAlmostEqual(row["by_indicator"]["time"], -4.0)
        self.assertEqual(row["reviews"], 1)

    def test_review_needs_a_choice_and_valid_effect(self):
        with self.assertRaises(ledger.LedgerError):
            ledger.review_preview(side_project(), profile(), calm_params(), "2026-07-15")
        with self.assertRaises(ledger.LedgerError):
            ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {4: 1})
        with self.assertRaises(ledger.LedgerError):
            ledger.add_review(self.side, profile(), calm_params(), "2026-07-15", {})


class CalibrationTest(unittest.TestCase):
    def decision_with(self, items):
        """每个 item 当作同一次对账里不同的影响。"""
        d = side_project()
        items = [dict(item, effect=k) for k, item in enumerate(items, 1)]
        d["reviews"] = [{"date": "2026-07-15", "month": 6, "note": "", "items": items}]
        return d

    def test_only_the_latest_review_of_each_effect_counts(self):
        d = side_project()
        miss = review_item("honor", 20, 5, 2, 10)
        hit = review_item("honor", 5, 5, 2, 10)
        d["reviews"] = [{"date": "2026-%02d-15" % m, "month": m - 1, "note": "", "items": [miss]}
                        for m in range(2, 8)]
        d["reviews"].append({"date": "2026-08-15", "month": 7, "note": "", "items": [hit]})
        cal = ledger.calibration([d])
        self.assertEqual(cal["honor"]["records"], 1)
        self.assertEqual(cal["honor"]["coverage"], 1.0)
        self.assertEqual(ledger.widen_factors([d]), {})
        d["reviews"].pop()
        self.assertEqual(ledger.calibration([d])["honor"]["records"], 1)
        self.assertEqual(ledger.widen_factors([d]), {})

    def test_ratio_and_coverage(self):
        d = self.decision_with([
            review_item("honor", 4, 5, 2, 10),
            review_item("honor", 12, 5, 2, 10),
            review_item("time", -4, -6, -6, -6),
        ])
        cal = ledger.calibration([d])
        self.assertAlmostEqual(cal["honor"]["ratio"], 1.6)
        self.assertAlmostEqual(cal["honor"]["coverage"], 0.5)
        self.assertFalse(cal["honor"]["widen"])
        self.assertEqual(cal["time"]["records"], 1)
        self.assertEqual(cal["time"]["with_range"], 0)
        self.assertIsNone(cal["time"]["coverage"])
        self.assertAlmostEqual(cal["time"]["ratio"], 4.0 / 6.0)
        self.assertNotIn("joy", cal)

    def test_widen_needs_five_records_and_low_coverage(self):
        miss = review_item("honor", 20, 5, 2, 10)
        hit = review_item("honor", 5, 5, 2, 10)
        four = self.decision_with([miss, miss, miss, hit])
        self.assertEqual(ledger.widen_factors([four]), {})
        five = self.decision_with([miss, miss, miss, hit, hit])
        self.assertEqual(ledger.widen_factors([five]), {"honor": 1.5})
        covered = self.decision_with([miss, miss, hit, hit, hit])
        self.assertEqual(ledger.widen_factors([covered]), {})

    def test_single_values_do_not_count_towards_coverage(self):
        fixed = review_item("time", -9, -6, -6, -6)
        self.assertEqual(ledger.widen_factors([self.decision_with([fixed] * 6)]), {})


class ReviewDueTest(unittest.TestCase):
    def test_nothing_chosen(self):
        self.assertEqual(ledger.review_due([side_project()], profile(), "2027-01-01"),
                         {"due": False, "last": None})

    def test_monthly_and_yearly(self):
        d = side_project()
        ledger.choose(d, "接", "2026-01-15")
        self.assertFalse(ledger.review_due([d], profile(), "2026-02-10")["due"])
        self.assertTrue(ledger.review_due([d], profile(), "2026-02-15")["due"])
        self.assertFalse(ledger.review_due([d], profile(cadence="year"), "2026-12-01")["due"])
        self.assertTrue(ledger.review_due([d], profile(cadence="year"), "2027-01-15")["due"])

    def test_counts_from_last_review(self):
        d = side_project()
        ledger.choose(d, "接", "2026-01-15")
        ledger.add_review(d, profile(), calm_params(), "2026-07-15", {2: -4})
        due = ledger.review_due([d], profile(), "2026-08-01")
        self.assertEqual(due, {"due": False, "last": "2026-07-15"})


if __name__ == "__main__":
    unittest.main()
