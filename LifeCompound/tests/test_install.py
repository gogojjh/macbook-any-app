"""install.sh --app 生成的“Life 人生路线”快捷方式。只在 macOS 上测。"""

import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

import lifecompound

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(ROOT, "install.sh")


@unittest.skipUnless(sys.platform == "darwin", "快捷方式只支持 macOS")
class AppShortcutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        self.data = os.path.join(self.tmp, "数据 目录's")
        self.apps = os.path.join(self.tmp, "apps")
        self.bin = os.path.join(self.tmp, "bin")
        for d in (self.home, self.apps, self.bin):
            os.makedirs(d)
        # 假的 open 和 osascript：只把收到的参数记下来，不真的打开浏览器或弹窗。
        for name in ("open", "osascript"):
            path = os.path.join(self.bin, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write('#!/bin/bash\nprintf "%%s\\n" "$@" > "%s"\n' % os.path.join(self.tmp, name + ".log"))
            os.chmod(path, 0o755)
        self.env = dict(os.environ, HOME=self.home, LIFECOMPOUND_HOME=self.data,
                        LIFECOMPOUND_APP_DIR=self.apps,
                        PATH=self.bin + os.pathsep + os.environ["PATH"])
        self.app = os.path.join(self.apps, "Life 人生路线.app")
        # 0.4.0 最早生成的快捷方式叫这个名字。
        self.old_app = os.path.join(self.apps, "人生路线.app")
        self.launcher = os.path.join(self.app, "Contents", "Resources", "route.sh")

    def install(self, *args):
        return subprocess.run([INSTALL] + list(args), env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)

    def launch(self):
        # 从访达启动时没有 LIFECOMPOUND_HOME，数据目录要靠安装时写进去的那一行。
        env = {k: v for k, v in self.env.items() if k != "LIFECOMPOUND_HOME"}
        return subprocess.run([self.launcher], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)

    def logged(self, name):
        path = os.path.join(self.tmp, name + ".log")
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            return f.read()

    def fill_examples(self):
        shutil.copy(os.path.join(ROOT, "examples", "profile.json"), os.path.join(self.data, "profile.json"))

    def test_plain_install_makes_no_app(self):
        done = self.install()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(os.listdir(self.apps), [])

    def test_unknown_argument_is_refused(self):
        done = self.install("--dock")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--dock", done.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claude")))

    def test_app_bundle(self):
        done = self.install("--app")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn(self.app, done.stdout)
        with open(os.path.join(self.app, "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        # 外壳是 osacompile 生成的小程序，它再去运行 route.sh。
        self.assertTrue(os.access(os.path.join(self.app, "Contents", "MacOS", info["CFBundleExecutable"]), os.X_OK))
        self.assertEqual(info["CFBundleName"], "Life 人生路线")
        self.assertTrue(info["LSUIElement"])
        self.assertIn("Life 人生路线", info["NSDocumentsFolderUsageDescription"])
        signed = subprocess.run(["codesign", "--verify", "--deep", "--strict", self.app],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(signed.returncode, 0, signed.stdout)
        self.assertEqual(info["CFBundleIdentifier"], "local.lifecompound.route")
        self.assertEqual(info["CFBundlePackageType"], "APPL")
        self.assertEqual(info["CFBundleShortVersionString"], lifecompound.__version__)
        self.assertRegex(info["NSHumanReadableCopyright"], r"^© \d{4} James Jiao$")
        self.assertTrue(os.stat(self.launcher).st_mode & stat.S_IXUSR)

    def test_install_twice(self):
        self.assertEqual(self.install("--app").returncode, 0)
        done = self.install("--app")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(os.listdir(self.apps), ["Life 人生路线.app"])

    def test_someone_elses_app_is_left_alone(self):
        os.makedirs(os.path.join(self.app, "Contents"))
        with open(os.path.join(self.app, "Contents", "Info.plist"), "w", encoding="utf-8") as f:
            f.write("别人的程序")
        done = self.install("--app")
        self.assertNotEqual(done.returncode, 0)
        with open(os.path.join(self.app, "Contents", "Info.plist"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "别人的程序")

    def test_old_name_made_by_this_script_is_replaced(self):
        self.assertEqual(self.install("--app").returncode, 0)
        os.rename(self.app, self.old_app)
        done = self.install("--app")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(os.listdir(self.apps), ["Life 人生路线.app"])
        self.assertIn(self.old_app, done.stdout)

    def test_old_name_of_someone_else_is_left_alone(self):
        os.makedirs(os.path.join(self.old_app, "Contents"))
        with open(os.path.join(self.old_app, "Contents", "Info.plist"), "w", encoding="utf-8") as f:
            f.write("别人的程序")
        done = self.install("--app")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(sorted(os.listdir(self.apps)), ["Life 人生路线.app", "人生路线.app"])

    def test_launch_renders_and_opens_the_page(self):
        self.assertEqual(self.install("--app").returncode, 0)
        self.fill_examples()
        done = self.launch()
        self.assertEqual(done.returncode, 0, done.stdout)
        page = os.path.join(self.data, "route.html")
        self.assertTrue(os.path.exists(page))
        self.assertEqual(self.logged("open"), page + "\n")
        self.assertIsNone(self.logged("osascript"))

    def test_launch_shows_the_reason_when_rendering_fails(self):
        self.assertEqual(self.install("--app").returncode, 0)
        with open(os.path.join(self.data, "profile.json"), "w", encoding="utf-8") as f:
            f.write("{ 坏的")
        done = self.launch()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIsNone(self.logged("open"))
        self.assertIn("错误：", self.logged("osascript"))

    def test_launch_says_so_when_the_code_has_moved(self):
        self.assertEqual(self.install("--app").returncode, 0)
        with open(self.launcher, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(os.path.join(ROOT, "skill", "lc"), text)
        with open(self.launcher, "w", encoding="utf-8") as f:
            f.write(text.replace(os.path.join(ROOT, "skill", "lc"), os.path.join(self.tmp, "搬走了", "lc")))
        self.launch()
        self.assertIsNone(self.logged("open"))
        self.assertIn("install.sh --app", self.logged("osascript"))


if __name__ == "__main__":
    unittest.main()
