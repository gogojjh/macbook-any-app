"""仓库自带的模板和默认参数里不能有哪个人自己的设定。"""

import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


class NothingPersonalTest(unittest.TestCase):
    def test_profile_template_is_blank(self):
        template = load("defaults", "profile.template.json")
        # 锚点是每个用户初始化时自己定的，模板里不能预先写好。
        self.assertEqual(template["anchors"], {})
        self.assertEqual(template["allocation"], {})
        for key in ("birth_year", "gender", "annual_income", "base_year", "saving_rate"):
            self.assertIsNone(template[key], key)

    def test_default_params_leave_personal_lists_empty(self):
        params = load("defaults", "params.default.json")["params"]
        # 年龄窗口是用户关心的项目，指数序列是用户选的指数，都在初始化时才填。
        self.assertEqual(params["age_windows"]["value"], [])
        self.assertEqual(params["index_returns"]["value"], [])


if __name__ == "__main__":
    unittest.main()
