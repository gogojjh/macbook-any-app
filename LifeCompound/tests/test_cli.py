import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import lifecompound
from lifecompound import cli, ledger

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")
SIDE = "2026-12-06-side-project"


class CliCase(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        self._old = os.environ.get("LIFECOMPOUND_HOME")
        os.environ["LIFECOMPOUND_HOME"] = self.home
        self.addCleanup(self._restore)

    def _restore(self):
        if self._old is None:
            os.environ.pop("LIFECOMPOUND_HOME", None)
        else:
            os.environ["LIFECOMPOUND_HOME"] = self._old

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def ok(self, *argv):
        code, out, err = self.run_cli(*argv)
        self.assertEqual(code, 0, err)
        return out

    def files(self):
        """数据目录里所有文件的内容，用来确认出错时没有写入。"""
        out = {}
        for root, _, names in os.walk(self.home):
            for name in names:
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    out[os.path.relpath(path, self.home)] = f.read()
        return out

    def failing(self, code, *argv, quiet=True):
        """命令应以 code 退出：stderr 有“错误：”、没有 Traceback、没有改动任何文件。

        quiet 为真时还要求 stdout 为空（init 出错前会先打印数据目录）。
        """
        before = self.files()
        got, out, err = self.run_cli(*argv)
        self.assertEqual(got, code, (argv, out, err))
        self.assertIn("错误：", err)
        self.assertNotIn("Traceback", err)
        if quiet:
            self.assertEqual(out, "", argv)
        self.assertEqual(self.files(), before, argv)
        return err

    def edit_json(self, path, change):
        doc = ledger.load(path)
        result = change(doc)
        if result is not None:
            doc = result
        ledger.write_json(path, doc)

    def install_examples(self):
        self.ok("init")
        shutil.copyfile(os.path.join(EXAMPLES, "profile.json"), ledger.profile_path(self.home))
        for name in os.listdir(os.path.join(EXAMPLES, "decisions")):
            shutil.copyfile(os.path.join(EXAMPLES, "decisions", name),
                            os.path.join(ledger.decisions_dir(self.home), name))

    def decision(self, ref=SIDE):
        return ledger.load(ledger.resolve_decision(self.home, ref))


class InitTest(CliCase):
    def test_init_creates_files_and_lists_what_is_missing(self):
        out = self.ok("init")
        self.assertTrue(os.path.isdir(ledger.decisions_dir(self.home)))
        self.assertIn("已创建：params.json", out)
        self.assertIn("还没填出生年", out)
        self.assertIn("index_returns", out)

    def test_init_keeps_existing_files(self):
        self.ok("init")
        path = ledger.profile_path(self.home)
        doc = ledger.load(path)
        doc["birth_year"] = 1990
        ledger.write_json(path, doc)
        out = self.ok("init")
        self.assertIn("已存在，保持不动：profile.json", out)
        self.assertEqual(ledger.load(path)["birth_year"], 1990)

    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            cli.main(["--version"])
        self.assertEqual(out.getvalue().strip(), "LifeCompound 0.4.0 · © 2026 James Jiao")


class ParamsTest(CliCase):
    def test_check_reports_stale_and_unfilled(self):
        self.ok("init")
        out = self.ok("params", "check", "--today", "2026-12-06")
        self.assertNotIn("已过期", out)
        self.assertIn("还没填：age_windows、index_returns", out)
        out = self.ok("params", "check", "--today", "2027-02-01")
        self.assertIn("已过期", out)
        self.assertIn("inflation", out)
        self.assertNotIn("wage_growth：", out)

    def test_set_keeps_history_and_show_prints_it(self):
        self.ok("init")
        out = self.ok("params", "set", "rmb_deposit_rate", "0.011", "--source", "某银行官网",
                      "--today", "2027-01-10")
        self.assertIn("0.0125 → 0.011", out)
        shown = json.loads(self.ok("params", "show", "rmb_deposit_rate"))["rmb_deposit_rate"]
        self.assertEqual(shown["value"], 0.011)
        self.assertEqual(shown["checked"], "2027-01-10")
        self.assertEqual(shown["source"], "某银行官网")
        self.assertEqual(shown["history"][-1]["value"], 0.0125)

    def test_set_accepts_lists_and_rejects_bad_json(self):
        self.ok("init")
        self.ok("params", "set", "inflation", "[0.0, 0.01, 0.02]", "--source", "统计局")
        shown = json.loads(self.ok("params", "show", "inflation"))["inflation"]
        self.assertEqual(shown["value"], [0.0, 0.01, 0.02])
        code, _, err = self.run_cli("params", "set", "inflation", "百分之二", "--source", "x")
        self.assertEqual(code, 1)
        self.assertIn("JSON", err)

    def test_show_unknown_key(self):
        self.ok("init")
        code, _, err = self.run_cli("params", "show", "nothing")
        self.assertEqual(code, 1)
        self.assertIn("参数库里没有 nothing", err)


class PointsTest(CliCase):
    def test_money_and_hours(self):
        self.install_examples()
        self.assertIn("30000 元 = 10.00 分", self.ok("points", "30000"))
        self.assertIn("每月 500 元 = 2.00 分每年", self.ok("points", "500", "--per-month"))
        self.assertIn("每周 5 小时 = 13.00 分每年", self.ok("points", "5", "--hours", "--per-week"))
        out = self.ok("points", "40000", "100000")
        self.assertIn("13.33 分", out)
        self.assertIn("33.33 分", out)

    def test_points_needs_profile(self):
        self.ok("init")
        code, _, err = self.run_cli("points", "30000")
        self.assertEqual(code, 2)
        self.assertIn("错误：还没填年收入", err)


class DecideTest(CliCase):
    def test_text_output(self):
        self.install_examples()
        out = self.ok("decide", SIDE, "--runs", "2000", "--today", "2026-12-06")
        self.assertIn("要不要接一个横向合作", out)
        self.assertIn("第 1 名 「接」", out)
        self.assertIn("第 2 名 「不接」", out)
        self.assertIn("时点 | 期望 | 中位数 | 最差一成 | 最好一成", out)
        self.assertIn("10 年 | ", out)
        self.assertIn("去掉极端情况后", out)
        self.assertIn("备注：未来三个月没有空档申请基金", out)
        self.assertIn("「接」胜「不接」：", out)
        self.assertNotIn("提醒：以下参数已过期", out)

    def test_json_output_and_stale_reminder(self):
        self.install_examples()
        result = json.loads(self.ok("decide", SIDE, "--runs", "2000", "--json", "--today", "2027-06-01"))
        self.assertEqual(result["order"], ["接", "不接"])
        self.assertEqual(result["runs"], 2000)
        self.assertEqual([h["years"] for h in result["options"][0]["horizons"]], [1, 3, 5, 8, 10])
        self.assertTrue(any(s["key"] == "inflation" for s in result["stale"]))
        out = self.ok("decide", SIDE, "--runs", "2000", "--today", "2027-06-01")
        self.assertIn("提醒：以下参数已过期", out)

    def test_accepts_path_and_file_name(self):
        self.install_examples()
        path = os.path.join(ledger.decisions_dir(self.home), SIDE + ".json")
        self.ok("decide", path, "--runs", "500")
        self.ok("decide", SIDE + ".json", "--runs", "500")

    def test_validation_errors_exit_2(self):
        self.install_examples()
        path = ledger.resolve_decision(self.home, SIDE)
        doc = ledger.load(path)
        doc["options"][0]["effects"][0]["indicator"] = "luck"
        ledger.write_json(path, doc)
        code, out, err = self.run_cli("decide", SIDE)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("错误：选项「接」第 1 条影响：未知指标 luck", err)

    def test_missing_file_exit_1(self):
        self.install_examples()
        code, _, err = self.run_cli("decide", "no-such-decision")
        self.assertEqual(code, 1)
        self.assertIn("错误：找不到选择文件：no-such-decision", err)

    def test_missing_param_exit_1(self):
        self.install_examples()
        path = ledger.params_path(self.home)
        pdoc = ledger.load(path)
        del pdoc["params"]["index_center"]
        ledger.write_json(path, pdoc)
        code, _, err = self.run_cli("decide", "2026-12-06-bonus", "--runs", "500")
        self.assertEqual(code, 1)
        self.assertIn("index_center", err)

    def test_bonus_example_ranks_three_options(self):
        self.install_examples()
        result = json.loads(self.ok("decide", "2026-12-06-bonus", "--runs", "2000", "--json"))
        self.assertEqual(len(result["options"]), 3)
        self.assertEqual(result["order"][-1], "花掉去旅游")

    def test_widen_is_stored_before_choosing(self):
        self.install_examples()
        other = self.decision("2026-12-06-bonus")
        other["chosen"] = "花掉去旅游"
        other["chosen_date"] = "2026-12-06"
        other["reviews"] = [{"date": "2027-01-06", "month": 1, "note": "", "items": [
            {"effect": k, "indicator": "joy", "actual": 20.0, "pred_mean": 4.0,
             "pred_median": 4.0, "pred_p10": 2.5, "pred_p90": 6.0} for k in range(1, 6)]}]
        ledger.write_json(ledger.resolve_decision(self.home, "2026-12-06-bonus"), other)
        out = self.ok("decide", SIDE, "--runs", "500")
        self.assertEqual(self.decision().get("widen"), {"joy": 1.5})
        self.assertIn("区间已自动放宽", out)
        self.assertIn("体验与心情 ×1.5", out)

    def test_stale_widen_removed_after_successful_run(self):
        self.install_examples()
        path = ledger.resolve_decision(self.home, SIDE)
        self.edit_json(path, lambda d: d.__setitem__("widen", {"honor": 1.5}))
        self.ok("decide", SIDE, "--runs", "200")
        self.assertNotIn("widen", self.decision())

    def test_failed_simulation_leaves_the_file_untouched(self):
        self.install_examples()
        path = ledger.resolve_decision(self.home, SIDE)

        def change(d):
            d["widen"] = {"honor": 1.5}
            d["options"][0]["effects"].append(
                {"indicator": "money", "shape": "compound", "value": [1, 2, 3], "bucket": "property"})
        self.edit_json(path, change)
        before = self.files()
        code, out, err = self.run_cli("decide", SIDE, "--runs", "200")
        self.assertNotEqual(code, 0)
        self.assertIn("错误：", err)
        self.assertIn("property_growth", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(self.files(), before)


class ChooseReviewTotalTest(CliCase):
    def test_full_cycle(self):
        self.install_examples()
        out = self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        self.assertIn("选了「接」", out)
        self.assertEqual(self.decision()["chosen"], "接")
        self.assertEqual(self.decision()["chosen_date"], "2026-12-06")

        out = self.ok("review", SIDE, "--today", "2027-06-06")
        self.assertIn("已过 6 个月", out)
        self.assertIn("序号 | 指标 | 形状", out)
        self.assertIn("2 | 可支配时间 | 持续", out)
        self.assertEqual(self.decision()["reviews"], [])

        out = self.ok("review", SIDE, "--today", "2027-06-06", "--actual", "1=6", "--actual", "2=-5.5",
                      "--note", "比预想的顺利")
        self.assertIn("第 1 条 金钱：实际 +6.0", out)
        self.assertIn("第 2 条 可支配时间：实际 -5.5", out)
        record = self.decision()["reviews"][0]
        self.assertEqual(record["date"], "2027-06-06")
        self.assertEqual(record["note"], "比预想的顺利")
        self.assertEqual([i["effect"] for i in record["items"]], [1, 2])

        out = self.ok("total", "--today", "2027-06-06")
        self.assertIn("累计总分：", out)
        self.assertIn("选了「接」", out)
        self.assertIn("已对账 1 次", out)
        self.assertIn("没走的路「不接」", out)
        self.assertIn("还没定的选择：年终奖放哪儿", out)
        self.assertIn("校准（对账记录）", out)
        self.assertEqual(ledger.read_snapshots(self.home), [])

        result = json.loads(self.ok("total", "--today", "2027-06-06", "--json", "--snapshot"))
        snaps = ledger.read_snapshots(self.home)
        self.assertEqual(len(snaps), 1)
        self.assertEqual(snaps[0]["date"], "2027-06-06")
        self.assertAlmostEqual(snaps[0]["total"], result["total"])
        self.assertAlmostEqual(result["by_indicator"]["time"], -5.5)

    def test_choose_unknown_option(self):
        self.install_examples()
        code, _, err = self.run_cli("choose", SIDE, "再想想")
        self.assertEqual(code, 1)
        self.assertIn("没有叫「再想想」的选项", err)

    def test_review_before_choosing(self):
        self.install_examples()
        code, _, err = self.run_cli("review", SIDE)
        self.assertEqual(code, 1)
        self.assertIn("错误：「要不要接一个横向合作」还没定选哪个", err)

    def test_review_bad_actual(self):
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        code, _, err = self.run_cli("review", SIDE, "--actual", "金钱=6")
        self.assertEqual(code, 1)
        self.assertIn("序号=分数", err)

    def test_total_without_decisions(self):
        self.install_examples()
        for name in os.listdir(ledger.decisions_dir(self.home)):
            os.remove(os.path.join(ledger.decisions_dir(self.home), name))
        out = self.ok("total", "--today", "2026-12-06")
        self.assertIn("累计总分：0.0", out)

    def test_total_reminds_when_review_is_due(self):
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        self.assertNotIn("超过一个周期", self.ok("total", "--today", "2026-12-20"))
        self.assertIn("超过一个周期", self.ok("total", "--today", "2027-02-10"))


class RenderTest(CliCase):
    def page(self):
        with io.open(os.path.join(self.home, "route.html"), encoding="utf-8") as f:
            return f.read()

    def test_writes_the_page_into_the_data_folder(self):
        self.install_examples()
        out = self.ok("render", "--today", "2026-12-06", "--decision", SIDE)
        self.assertIn(os.path.join(self.home, "route.html"), out)
        self.assertIn("岔路口：要不要接一个横向合作", out)
        html = self.page()
        self.assertIn("<title>人生路线", html)
        self.assertIn("要不要接一个横向合作", html)
        self.assertNotIn("__DATA__", html)

    def test_json_names_the_default_fork(self):
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        doc = json.loads(self.ok("render", "--today", "2026-12-06", "--json"))
        self.assertEqual(doc["path"], os.path.join(self.home, "route.html"))
        self.assertEqual(doc["fork"], "年终奖放哪儿")

    def test_unknown_decision(self):
        self.install_examples()
        code, _, err = self.run_cli("render", "--decision", "没有这个")
        self.assertEqual(code, 1)
        self.assertIn("找不到选择文件", err)

    def test_broken_snapshot_is_reported_without_a_traceback(self):
        self.install_examples()
        with io.open(ledger.snapshots_path(self.home), "w", encoding="utf-8") as f:
            f.write('{"total": 1}\n')
        code, _, err = self.run_cli("render", "--today", "2026-12-06")
        self.assertEqual(code, 1)
        self.assertIn("date", err)
        self.assertNotIn("Traceback", err)
        self.assertFalse(os.path.exists(os.path.join(self.home, "route.html")))

    def test_invalid_decision_file_stops_the_render(self):
        self.install_examples()
        path = os.path.join(ledger.decisions_dir(self.home), SIDE + ".json")
        doc = ledger.load(path)
        doc["options"][0]["effects"][0]["indicator"] = "nope"
        ledger.write_json(path, doc)
        code, _, err = self.run_cli("render", "--today", "2026-12-06")
        self.assertEqual(code, 2)
        self.assertTrue(any(line.startswith("错误：") for line in err.splitlines()), err)
        self.assertFalse(os.path.exists(os.path.join(self.home, "route.html")))

    def test_decision_outside_the_data_folder(self):
        self.install_examples()
        outside = os.path.join(EXAMPLES, "decisions", SIDE + ".json")
        code, _, err = self.run_cli("render", "--decision", outside)
        self.assertEqual(code, 1)
        self.assertIn("只能画数据目录里的选择", err)

    def test_empty_ledger_still_renders(self):
        self.install_examples()
        for name in os.listdir(ledger.decisions_dir(self.home)):
            os.remove(os.path.join(ledger.decisions_dir(self.home), name))
        out = self.ok("render", "--today", "2026-12-06")
        self.assertIn("还没有选择", out)
        self.assertIn("<title>人生路线", self.page())


class NoCommandTest(CliCase):
    def test_no_command_prints_help(self):
        code, out, _ = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("decide", out)

    def test_params_without_subcommand_prints_params_help(self):
        code, out, _ = self.run_cli("params")
        self.assertEqual(code, 1)
        self.assertIn("check", out)
        self.assertIn("set", out)
        self.assertNotIn("decide", out)


BAD_DAYS = ("xx", "20270201", "2026-13-01", "2026-02-30")


class TodayTest(CliCase):
    def test_bad_today_is_rejected_before_anything_runs(self):
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        commands = [
            ("choose", SIDE, "不接"),
            ("params", "set", "inflation", "0.01", "--source", "统计局"),
            ("total", "--snapshot"),
            ("review", SIDE, "--actual", "1=6"),
            ("decide", SIDE, "--runs", "200"),
            ("params", "check"),
        ]
        for bad in BAD_DAYS:
            for argv in commands:
                with self.subTest(today=bad, argv=argv):
                    err = self.failing(1, *(argv + ("--today", bad)))
                    self.assertIn("--today 要写成 YYYY-MM-DD", err)
                    self.assertIn(bad, err)
        self.assertEqual(ledger.read_snapshots(self.home), [])


class ActualTest(CliCase):
    def test_non_finite_actual_is_rejected(self):
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        for bad in ("1=nan", "1=inf", "1=-inf", "1=1e400"):
            with self.subTest(bad):
                err = self.failing(1, "review", SIDE, "--today", "2027-06-06", "--actual", bad)
                self.assertIn("有限", err)
        self.assertEqual(self.decision()["reviews"], [])
        self.assertFalse(os.path.exists(ledger.snapshots_path(self.home)))


class ParamsSetValueTest(CliCase):
    def test_non_finite_values_are_rejected(self):
        self.ok("init")
        cases = [
            ("inflation", "NaN"), ("inflation", "Infinity"), ("inflation", "-Infinity"),
            ("inflation", "1e400"), ("inflation", "[0.0, NaN, 0.03]"),
            ("plan_15_5", '{"income_growth": NaN}'), ("retirement_age", '{"a": [1, {"b": -Infinity}]}'),
        ]
        for key, raw in cases:
            with self.subTest(key=key, raw=raw):
                # 以 - 开头的值 argparse 会当成选项，放在 -- 后面
                err = self.failing(2, "params", "set", "--source", "x", "--", key, raw)
                self.assertIn(key, err)
                self.assertIn("NaN", err)
        err = self.failing(2, "params", "set", "my_note", '{"x": [1e400]}', "--source", "x",
                           "--valid-days", "30")
        self.assertIn("my_note", err)

    def test_value_types_follow_how_the_code_uses_them(self):
        self.ok("init")
        bad = [
            ("wage_growth", '"5%"'), ("inflation", '"abc"'), ("inflation", "[0.03, 0.01, 0.02]"),
            ("rmb_deposit_rate", "-1"), ("rmb_deposit_rate", "[0.01]"), ("fx_volatility", "-0.1"),
            ("index_returns", "[0.1, -1]"), ("joy_fade_months", "-3"), ("rate.honor", "[]"),
        ]
        for key, raw in bad:
            with self.subTest(key=key, raw=raw):
                err = self.failing(2, "params", "set", key, raw, "--source", "x")
                self.assertIn(key, err)
        for key, raw in (("wage_growth", "null"), ("index_returns", "[0.1, -0.4, 0.2, 0.3, 0.05]"),
                         ("joy_fade_months", "12"), ("plan_15_5", '"随便写"')):
            with self.subTest(key=key, raw=raw):
                self.ok("params", "set", key, raw, "--source", "x")
        self.ok("params", "set", "property_growth", "[0.0, 0.02, 0.04]", "--source", "x",
                "--valid-days", "90")
        self.ok("params", "set", "property_growth", "null", "--source", "x")

    def test_valid_days_must_be_positive(self):
        self.ok("init")
        for bad in ("0", "-5"):
            with self.subTest(bad):
                err = self.failing(1, "params", "set", "inflation", "0.01", "--source", "x",
                                   "--valid-days", bad)
                self.assertIn("--valid-days", err)
        err = self.failing(1, "params", "set", "brand_new", "1", "--source", "x")
        self.assertIn("有效天数", err)


def _drop(key, field):
    def change(doc):
        del doc["params"][key][field]
    return change


def _put(key, field, value):
    def change(doc):
        doc["params"][key][field] = value
    return change


BROKEN_PARAMS = [
    ("params.json", lambda doc: []),
    ("rmb_deposit_rate", _drop("rmb_deposit_rate", "checked")),
    ("fx_volatility", _put("fx_volatility", "checked", "yy")),
    ("index_center", _put("index_center", "valid_days", "90")),
    ("inflation", _put("inflation", "value", "abc")),
]


class BrokenParamsTest(CliCase):
    def break_params(self, change):
        self.edit_json(ledger.params_path(self.home), change)

    def test_commands_that_read_params_exit_2(self):
        for name, change in BROKEN_PARAMS:
            shutil.rmtree(self.home)
            os.makedirs(self.home)
            self.install_examples()
            self.ok("choose", SIDE, "接", "--today", "2026-12-06")
            self.break_params(change)
            for argv in (("params", "check"), ("params", "show"), ("decide", "2026-12-06-bonus",
                         "--runs", "200"), ("total",), ("review", SIDE, "--today", "2027-01-06"),
                         ("init",)):
                with self.subTest(name=name, argv=argv):
                    err = self.failing(2, *argv, quiet=argv != ("init",))
                    self.assertIn(name, err)

    def test_params_set_can_repair(self):
        self.install_examples()
        self.break_params(_put("inflation", "value", "abc"))
        self.ok("params", "set", "inflation", "[0.0, 0.01, 0.02]", "--source", "统计局")
        self.assertEqual(self.ok("params", "check", "--today", "2026-12-06").count("错误"), 0)

        self.break_params(_drop("rmb_deposit_rate", "checked"))
        self.ok("params", "set", "rmb_deposit_rate", "0.011", "--source", "银行", "--today", "2027-01-10")
        shown = json.loads(self.ok("params", "show", "rmb_deposit_rate"))["rmb_deposit_rate"]
        self.assertEqual(shown["checked"], "2027-01-10")
        self.assertEqual(shown["history"][-1], {"value": 0.0125, "source": shown["history"][-1]["source"]})

        self.break_params(_put("fx_volatility", "valid_days", "x"))
        self.ok("params", "set", "fx_volatility", "0.05", "--source", "x", "--valid-days", "90")

    def test_params_set_refuses_when_result_still_broken(self):
        self.install_examples()
        self.break_params(_put("index_center", "checked", "yy"))
        err = self.failing(2, "params", "set", "inflation", "0.02", "--source", "x")
        self.assertIn("index_center", err)

    def test_params_set_needs_object_and_params_object(self):
        self.install_examples()
        self.break_params(lambda doc: [])
        self.assertIn("params.json", self.failing(2, "params", "set", "inflation", "0.02", "--source", "x"))
        self.break_params(lambda doc: {"schema": 1, "params": []})
        self.assertIn("params", self.failing(2, "params", "set", "inflation", "0.02", "--source", "x"))
        self.break_params(lambda doc: {"schema": 1, "params": {"inflation": "坏了"}})
        self.assertIn("有效天数", self.failing(1, "params", "set", "inflation", "0.02", "--source", "x"))
        self.ok("params", "set", "inflation", "0.02", "--source", "x", "--valid-days", "30")


class OSErrorTest(CliCase):
    def test_home_is_a_plain_file(self):
        path = os.path.join(self.home, "plain")
        with open(path, "w") as f:
            f.write("x")
        os.environ["LIFECOMPOUND_HOME"] = path
        code, out, err = self.run_cli("init")
        self.assertEqual(code, 1)
        self.assertIn("错误：", err)
        self.assertNotIn("Traceback", err)
        with open(path) as f:
            self.assertEqual(f.read(), "x")


class OtherInputTest(CliCase):
    def test_notes_must_be_a_list_of_strings(self):
        self.install_examples()
        self.edit_json(ledger.resolve_decision(self.home, SIDE),
                       lambda d: d["options"][0].__setitem__("notes", "一句话"))
        err = self.failing(2, "decide", SIDE, "--runs", "200")
        self.assertIn("notes", err)

    def test_runs_must_be_positive(self):
        self.install_examples()
        for bad in ("0", "-3"):
            with self.subTest(bad):
                self.assertIn("--runs", self.failing(1, "decide", SIDE, "--runs", bad))

    def test_points_must_be_finite(self):
        self.install_examples()
        for bad in ("nan", "inf", "-inf", "1e400"):
            with self.subTest(bad):
                self.failing(1, "points", "--", "100", bad)

    def test_rank_horizon_null(self):
        self.install_examples()
        self.edit_json(ledger.profile_path(self.home), lambda p: p.__setitem__("rank_horizon", None))
        self.assertIn("rank_horizon", self.failing(2, "decide", SIDE, "--runs", "200"))


class BrokenReviewTest(CliCase):
    def chosen_file(self):
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        return ledger.resolve_decision(self.home, SIDE)

    def test_bad_reviews_and_chosen_date_exit_2(self):
        for key, value in (("reviews", [{"foo": 1}]), ("chosen_date", 5)):
            with self.subTest(key=key):
                path = self.chosen_file()
                self.edit_json(path, lambda d: d.__setitem__(key, value))
                self.failing(2, "total", "--today", "2027-06-06")

    def test_unsavable_character_stops_snapshot(self):
        path = self.chosen_file()
        self.edit_json(path, lambda d: d.__setitem__("title", "x"))
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace('"title": "x"', '"title": "\\ud800"'))
        self.assertIn("\\ud800", open(path, encoding="utf-8").read())
        self.failing(1, "total", "--today", "2027-06-06", "--snapshot")
        self.assertFalse(os.path.exists(os.path.join(self.home, "snapshots.jsonl")))


class MoreCoverageTest(CliCase):
    def test_review_json_preview_and_write(self):
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        rows = json.loads(self.ok("review", SIDE, "--today", "2027-06-06", "--json"))
        self.assertEqual([r["effect"] for r in rows], list(range(1, len(rows) + 1)))
        self.assertEqual(rows[1]["indicator"], "time")
        self.assertEqual(rows[0]["month"], 6)
        self.assertEqual(self.decision()["reviews"], [])
        record = json.loads(self.ok("review", SIDE, "--today", "2027-06-06", "--json",
                                    "--actual", "2=-5.5", "--note", "备注"))
        self.assertEqual(record["date"], "2027-06-06")
        self.assertEqual(record["note"], "备注")
        self.assertEqual(record["items"][0]["actual"], -5.5)
        self.assertEqual(self.decision()["reviews"], [record])

    def test_total_with_invalid_decision_exit_2(self):
        self.install_examples()
        self.edit_json(ledger.resolve_decision(self.home, SIDE),
                       lambda d: d["options"][0]["effects"][0].__setitem__("indicator", "luck"))
        err = self.failing(2, "total", "--today", "2026-12-06", "--snapshot")
        self.assertIn("要不要接一个横向合作", err)
        self.assertIn("luck", err)

    def test_choose_again_after_review(self):
        # 现有行为：有对账记录后改选别的选项会被拒绝（退出 1，文件不变）；
        # 重新选同一个选项是允许的，只会更新 chosen_date。
        self.install_examples()
        self.ok("choose", SIDE, "接", "--today", "2026-12-06")
        self.ok("review", SIDE, "--today", "2027-06-06", "--actual", "1=6")
        err = self.failing(1, "choose", SIDE, "不接", "--today", "2027-06-07")
        self.assertIn("已经有对账记录，不能改选", err)
        self.ok("choose", SIDE, "接", "--today", "2027-06-07")
        self.assertEqual(self.decision()["chosen"], "接")
        self.assertEqual(self.decision()["chosen_date"], "2027-06-07")
        self.assertEqual(len(self.decision()["reviews"]), 1)


class PreviewTest(CliCase):
    """一年预估：只算不写，不需要个人资料。"""

    def test_table_is_in_yuan_and_nothing_is_written(self):
        self.ok("init")
        before = self.files()
        out = self.ok("preview", "100000", "--bucket", "rmb_deposit", "--runs", "200",
                      "--today", "2026-12-06")
        self.assertIn("一年预估 · 100000 元 · 模拟 200 次", out)
        self.assertIn("去向 | 口径 | 期望 | 中位数 | 最差一成 | 最好一成 | 亏本概率", out)
        self.assertIn("人民币存款 | 账面 | +1250 | +1250 | +1250 | +1250 | 0%", out)
        self.assertIn("人民币存款 | 实际购买力 | ", out)
        self.assertIn("不是预测", out)
        self.assertIn("不是投资建议", out)
        self.assertNotIn("汇率", out)
        self.assertNotIn("已过期", out)
        self.assertEqual(self.files(), before)

    def test_default_lists_every_bucket_that_has_params(self):
        self.ok("init")
        out = self.ok("preview", "50000", "--runs", "300", "--today", "2026-12-06")
        for name in ("人民币存款", "外币定存", "指数"):
            self.assertIn("  %s | 账面 | " % name, out)
        self.assertNotIn("房产", out)
        self.assertNotIn("人民币存款 | 不含汇率", out)
        self.assertIn("  指数 | 不含汇率 | ", out)
        self.assertIn("“不含汇率”是按外币本身计的账面数", out)
        self.assertIn("已经算上汇率变动", out)

    def test_foreign_deposit_without_exchange_rate_is_a_fixed_number(self):
        self.ok("init")
        out = self.ok("preview", "100000", "--bucket", "fx_deposit", "--runs", "300",
                      "--today", "2026-12-06")
        line = [x for x in out.splitlines() if "外币定存 | 不含汇率 | " in x][0]
        cells = [c.strip() for c in line.split("|")]
        self.assertEqual(len(set(cells[2:6])), 1, line)
        self.assertTrue(cells[2].startswith("+"), line)
        self.assertEqual(cells[6], "0%")

    def test_json_output(self):
        self.ok("init")
        doc = json.loads(self.ok("preview", "100000", "--bucket", "index", "--bucket", "fx_deposit",
                                 "--runs", "300", "--seed", "3", "--json", "--today", "2026-12-06"))
        self.assertEqual(doc["amount"], 100000)
        self.assertEqual(doc["runs"], 300)
        self.assertEqual(doc["seed"], 3)
        self.assertEqual([r["bucket"] for r in doc["rows"]], ["index", "fx_deposit"])
        self.assertEqual(sorted(doc["rows"][0]["nominal"]), ["loss_prob", "mean", "median", "p10", "p90"])
        for row in doc["rows"]:
            self.assertEqual(sorted(row["no_fx"]), ["loss_prob", "mean", "median", "p10", "p90"])
        self.assertEqual(doc["stale"], [])

    def test_stale_params_are_reported(self):
        self.ok("init")
        out = self.ok("preview", "100000", "--runs", "100", "--today", "2028-01-01")
        self.assertIn("已过期", out)

    def test_bad_input(self):
        self.ok("init")
        for bad in ("0", "nan", "inf"):
            with self.subTest(bad=bad):
                self.assertIn("金额", self.failing(1, "preview", bad))
        self.assertIn("金额", self.failing(1, "preview", "--runs", "100", "--", "-5"))
        self.assertIn("--runs", self.failing(1, "preview", "1000", "--runs", "0"))
        self.assertIn("property_growth", self.failing(1, "preview", "1000", "--bucket", "property"))


class EntryPointTest(unittest.TestCase):
    def test_skill_lc_version(self):
        out = subprocess.run([os.path.join(ROOT, "skill", "lc"), "--version"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        self.assertIn(lifecompound.__version__, out.stdout.decode("utf-8"))

    def test_python_m_version(self):
        out = subprocess.run([sys.executable, "-m", "lifecompound", "--version"], cwd=ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        self.assertIn(lifecompound.__version__, out.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
