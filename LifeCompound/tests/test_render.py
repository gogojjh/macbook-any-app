import copy
import json
import re
import unittest

from lifecompound import ledger, render, simulate
from tests.helpers import calm_params, profile
from tests.test_ledger import side_project, trip

TODAY = "2026-07-15"
RUNS = 300


def many_options():
    return {"schema": 1, "id": "many", "title": "去哪儿", "date": "2026-07-01", "seed": 3,
            "options": [{"name": "选项%d" % i,
                         "effects": [{"indicator": "joy", "shape": "once", "value": i}]}
                        for i in range(1, 7)],
            "chosen": None, "reviews": []}


def build(decisions, snapshots=(), today=TODAY, fork=None, prof=None):
    return render.build_data(decisions, list(snapshots), prof or profile(), calm_params(), today,
                             fork=fork, runs=RUNS)


class PickForkTest(unittest.TestCase):
    def test_latest_pending_first_then_latest_chosen(self):
        side, tr = side_project(), trip()
        self.assertIs(render.pick_fork([side, tr]), tr)
        ledger.choose(tr, "去", "2026-03-01")
        self.assertIs(render.pick_fork([side, tr]), side)
        ledger.choose(side, "接", "2026-01-15")
        self.assertIs(render.pick_fork([side, tr]), tr)
        self.assertIsNone(render.pick_fork([]))


class StoneTest(unittest.TestCase):
    def test_only_negative_once_effects_count(self):
        option = {"name": "x", "effects": [
            {"indicator": "money", "shape": "once", "value": [-8, -5, -3]},
            {"indicator": "joy", "shape": "once", "value": 2},
            {"indicator": "time", "shape": "recurring", "value_per_year": -12},
        ]}
        self.assertAlmostEqual(render.stone(option, {"money": 2}), -10.0)
        self.assertEqual(render.stone({"name": "空"}, {}), 0.0)


class BuildDataTest(unittest.TestCase):
    def test_pending_fork_matches_the_simulation(self):
        side = side_project()
        data = build([side])
        fork = data["fork"]
        self.assertEqual(fork["title"], "接不接横向")
        self.assertIsNone(fork["chosen"])
        self.assertEqual(fork["t"], -181)
        self.assertEqual(fork["base"], 0.0)
        self.assertEqual(data["total"], 0.0)
        self.assertEqual(data["past"], [{"t": -181, "v": 0.0}, {"t": 0, "v": 0.0}])
        self.assertEqual(data["signs"], [])

        months = [p["m"] for p in fork["options"][0]["path"]]
        self.assertEqual(months, list(range(0, 121, 6)))
        result = simulate.run(side, profile(), calm_params(), months=months, runs=RUNS)
        by_name = {o["name"]: o for o in result["options"]}
        for opt in fork["options"]:
            want = by_name[opt["name"]]
            self.assertEqual(opt["rank"], want["rank"])
            self.assertAlmostEqual(opt["final"], want["horizons"][-1]["mean"], places=3)
            self.assertAlmostEqual(opt["path"][2]["mean"], want["horizons"][2]["mean"], places=3)
            self.assertEqual([f["m"] for f in opt["flags"]], [12, 36, 60, 96, 120])
        # 每年少 12 分时间，十年下来“接”排在后面。
        self.assertEqual([(o["rank"], o["name"]) for o in fork["options"]], [(1, "不接"), (2, "接")])
        taken = fork["options"][1]
        self.assertEqual(taken["stone"], -5.0)
        # 第 0 个月：金钱 -5 和荣誉 +5 正好抵消。
        self.assertEqual(taken["path"][0]["mean"], 0.0)
        self.assertEqual(taken["path"][2]["mean"], -5.0 - 12.0 + round(5 * 1.09, 3))
        self.assertEqual(fork["options"][0]["stone"], 0.0)

    def test_end_is_the_last_point_and_final_is_the_rank_month(self):
        # 排名时点不是最后一个时点时，终点高度用 end，卡片上的期望仍是排名时点的 final。
        prof = profile()
        prof["rank_horizon"] = 5
        fork = build([side_project()], prof=prof)["fork"]
        self.assertEqual(fork["rank_month"], 60)
        for opt in fork["options"]:
            self.assertEqual(opt["end"], opt["path"][-1]["mean"])
            at_rank = [p for p in opt["path"] if p["m"] == 60][0]
            self.assertEqual(opt["final"], at_rank["mean"])
        self.assertTrue(any(o["end"] != o["final"] for o in fork["options"]))

    def test_end_equals_final_by_default(self):
        fork = build([side_project()])["fork"]
        for opt in fork["options"]:
            self.assertEqual(opt["end"], opt["final"])

    def test_chosen_fork_base_excludes_its_own_value(self):
        side, tr = side_project(), trip()
        ledger.choose(side, "接", "2026-01-15")
        ledger.choose(tr, "去", "2026-03-01")
        data = build([side, tr], fork=side)
        total = ledger.total([side, tr], profile(), calm_params(), TODAY)
        self.assertAlmostEqual(data["total"], total["total"], places=3)
        self.assertAlmostEqual(data["by_indicator"]["joy"], 3.0)
        self.assertAlmostEqual(data["fork"]["base"], 3.0)
        self.assertEqual(data["fork"]["chosen"], "接")
        self.assertEqual([(o["name"], o["chosen"]) for o in data["fork"]["options"]],
                         [("不接", False), ("接", True)])
        self.assertEqual(len(data["signs"]), 1)
        sign = data["signs"][0]
        self.assertEqual((sign["title"], sign["chosen"], sign["value"]), ("去不去旅游", "去", 3.0))
        self.assertEqual(sign["not_taken"], [{"name": "不去", "value": 0.0}])
        self.assertEqual(data["pending"], [])
        self.assertEqual(data["fork"]["actual"], [])

    def test_default_fork_and_pending_list(self):
        side, tr = side_project(), trip()
        ledger.choose(tr, "去", "2026-03-01")
        many = many_options()
        data = build([side, tr, many])
        self.assertEqual(data["fork"]["title"], "去哪儿")
        self.assertEqual(data["pending"], ["接不接横向"])
        self.assertEqual([s["title"] for s in data["signs"]], ["去不去旅游"])

    def test_snapshots_between_start_and_today_make_the_past_road(self):
        side = side_project()
        ledger.choose(side, "接", "2026-01-15")
        snaps = [{"date": "2026-01-15", "total": -5.0}, {"date": "2026-04-15", "total": -7.5},
                 {"date": "2026-03-15", "total": -6.5}, {"date": TODAY, "total": 99.0}]
        data = build([side], snaps)
        self.assertEqual([p["t"] for p in data["past"]], [-181, -122, -91, 0])
        self.assertEqual([p["v"] for p in data["past"]][:3], [0.0, -6.5, -7.5])
        self.assertAlmostEqual(data["past"][-1]["v"], data["total"])

    def test_no_past_when_the_first_decision_is_today(self):
        data = build([side_project(date=TODAY)])
        self.assertEqual(data["past"], [{"t": 0, "v": 0.0}])
        self.assertEqual(data["fork"]["t"], 0)

    def test_actual_line_follows_the_reviews(self):
        side = side_project()
        ledger.choose(side, "接", "2026-01-15")
        ledger.add_review(side, profile(), calm_params(), "2026-04-15", {2: -6})
        data = build([side])
        actual = data["fork"]["actual"]
        self.assertEqual([p["t"] for p in actual], [-181, -91, 0])
        self.assertAlmostEqual(actual[0]["v"], 0.0)
        at_review = ledger.decision_value(side, profile(), calm_params(), "2026-04-15")["value"]
        self.assertAlmostEqual(actual[1]["v"], at_review, places=3)
        self.assertAlmostEqual(actual[2]["v"], data["total"], places=3)

    def test_at_most_four_branches_and_chosen_is_always_drawn(self):
        many = many_options()
        data = build([many])
        self.assertEqual([o["name"] for o in data["fork"]["options"]],
                         ["选项6", "选项5", "选项4", "选项3"])
        self.assertEqual([o["name"] for o in data["fork"]["more"]], ["选项2", "选项1"])
        ledger.choose(many, "选项1", "2026-07-01")
        data = build([many])
        self.assertEqual([o["name"] for o in data["fork"]["options"]],
                         ["选项6", "选项5", "选项4", "选项1"])
        self.assertEqual([o["name"] for o in data["fork"]["more"]], ["选项3", "选项2"])

    def test_empty_ledger(self):
        data = build([])
        self.assertIsNone(data["fork"])
        self.assertEqual(data["past"], [{"t": 0, "v": 0.0}])
        self.assertEqual(len(data["indicators"]), 8)


class SettingsTest(unittest.TestCase):
    """页面上“初始设置”一块的数据：只整理个人资料和参数库里已有的内容。"""

    def settings(self, pvals=None, **over):
        return render.settings(profile(**over), pvals or calm_params(), TODAY)

    def test_scale_and_basics(self):
        s = self.settings(allocation={"fx_deposit": 0.75, "rmb_deposit": 0.25})
        self.assertEqual(s["point_yuan"], 3000.0)
        self.assertEqual(s["point_hours"], 20)
        self.assertEqual(s["health_year_points"], 100)
        self.assertEqual(s["birth_year"], 1990)
        self.assertEqual(s["base_year"], 2026)
        self.assertEqual(s["saving_rate"], 0.5)
        self.assertEqual(s["cadence"], "month")
        self.assertEqual(s["allocation"], [{"name": "外币定存", "share": 0.75},
                                           {"name": "人民币存款", "share": 0.25}])
        self.assertEqual(s["weights"]["honor"], 1)
        self.assertEqual(len(s["weights"]), 8)
        self.assertNotIn("annual_income", s)
        self.assertNotIn("notes", s)

    def test_anchors_keep_indicator_and_tier_order(self):
        anchors = {
            "joy": {"小": ["一顿很开心的饭", 0.2], "大": ["一年都有劲", 25]},
            "honor": {"小": ["一篇会议论文", 3], "中下": ["一篇好会议", 8], "中": ["一篇顶刊", 15],
                      "中上": ["一篇更好的", 40], "大": ["一项人才项目", 80]},
        }
        got = self.settings(anchors=anchors)["anchors"]
        self.assertEqual([a["key"] for a in got], ["honor", "joy"])
        self.assertEqual(got[0]["name"], "科研荣誉")
        self.assertEqual([t["tier"] for t in got[0]["tiers"]], ["小", "中下", "中", "中上", "大"])
        self.assertEqual(got[0]["tiers"][4], {"tier": "大", "what": "一项人才项目", "points": 80})
        self.assertEqual(got[1]["tiers"][0], {"tier": "小", "what": "一顿很开心的饭", "points": 0.2})

    def test_free_form_anchors_do_not_break_the_page(self):
        for odd in (None, [], "文字", 3, {"honor": "一句话"}, {"honor": {"小": "只有一句话"}},
                    {"honor": {"小": ["事", "不是数"]}}, {"没有这个指标": {"小": ["事", 1]}}):
            with self.subTest(odd=odd):
                got = self.settings(anchors=odd)["anchors"]
                json.dumps(got)
        self.assertEqual(self.settings(anchors={"honor": {"小": "只有一句话"}})["anchors"],
                         [{"key": "honor", "name": "科研荣誉",
                           "tiers": [{"tier": "小", "what": "只有一句话", "points": None}]}])
        self.assertEqual(self.settings(anchors={"没有这个指标": {"小": ["事", 1]}})["anchors"], [])

    def test_age_windows(self):
        windows = [{"name": "项目甲", "max_age": 38, "last_year": 2032, "source": "链接"},
                   {"name": "项目乙", "max_age": 35, "last_year": 2025},
                   {"name": "项目丙", "max_age": 45}]
        got = self.settings(pvals=calm_params(age_windows=windows))["age_windows"]
        self.assertEqual(got, [
            {"name": "项目甲", "max_age": 38, "last_year": 2032, "passed": False},
            {"name": "项目乙", "max_age": 35, "last_year": 2025, "passed": True},
            {"name": "项目丙", "max_age": 45, "last_year": None, "passed": False},
        ])

    def test_free_form_age_windows_are_left_out(self):
        for odd in (None, [], "文字", {"male": 63}, True, [3, "x", {"max_age": 35}]):
            with self.subTest(odd=odd):
                self.assertEqual(self.settings(pvals=calm_params(age_windows=odd))["age_windows"], [])

    def test_build_data_carries_settings_even_without_decisions(self):
        data = build([])
        self.assertEqual(data["settings"], render.settings(profile(), calm_params(), TODAY))


class PageTest(unittest.TestCase):
    def setUp(self):
        side = side_project()
        side["options"][0]["notes"] = ["</script><b>不该变成标签</b>", "<!-- 注释 --> 行分隔 段分隔 "]
        self.data = build([side])
        self.html = render.page(self.data)

    def test_page_is_self_contained(self):
        for banned in ("<script src", "<link", "<img", "<iframe", "http://", "https://",
                       "@import", "url(", "fetch(", "XMLHttpRequest", "innerHTML"):
            self.assertNotIn(banned, self.html, banned)

    def test_page_has_a_settings_section(self):
        self.assertIn('id="settings"', self.html)
        self.assertIn("初始设置", self.html)

    def test_footer_horizons_follow_the_data(self):
        self.assertIn('id="hz"', self.html)
        self.assertNotIn("做出选择后 1、3、5、8、10 年", self.html)
        self.assertIn('document.getElementById("hz").textContent', self.html)

    def test_embedded_data_round_trips_and_cannot_close_the_script(self):
        found = re.search(r'<script type="application/json" id="data">(.*?)</script>',
                          self.html, re.S)
        self.assertIsNotNone(found)
        self.assertNotIn("<", found.group(1))
        self.assertEqual(json.loads(found.group(1)), json.loads(json.dumps(self.data)))
        self.assertNotIn(render.MARK, self.html)
        self.assertEqual(self.html.count("</script>"), 2)
