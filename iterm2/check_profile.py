#!/usr/bin/env python3
"""检查 terminator.json 的结构和快捷键表。用法：python3 -I check_profile.py terminator.json"""
import json
import sys

GUID = "FD5A0F6C-742A-4CFE-A72A-94C817BC3E50"
CTRL_SHIFT = 0x60000
OPTION_ARROW = 0x280000          # Option + 数字键盘标志，方向键总带后者
CTRL_SHIFT_ARROW = 0x260000
LEFT, RIGHT, UP, DOWN = 0xF702, 0xF703, 0xF700, 0xF701


def letter(ch, mask):
    """⌃⇧ 加字母可能记录成大写或小写，两种都要有。"""
    return [f"0x{ord(ch.lower()):x}-0x{mask:x}", f"0x{ord(ch.upper()):x}-0x{mask:x}"]


EXPECTED = {}
for ch, action, text in [
    ("e", 29, GUID), ("o", 28, GUID), ("t", 27, GUID),
    ("w", 25, "Close"), ("x", 25, "Maximize Active Pane"),
    ("n", 30, ""), ("p", 31, ""),
    ("c", 25, "Copy"), ("v", 25, "Paste"), ("f", 25, "Find…"),
]:
    for key in letter(ch, CTRL_SHIFT):
        EXPECTED[key] = (action, text)
EXPECTED["0x61-0x80000"] = (25, "Broadcast Input to All Panes in Current Tab")
EXPECTED["0x6f-0x80000"] = (25, "Send Input to Current Session Only")
for arrow, select, resize in [(LEFT, 18, 51), (RIGHT, 19, 52), (UP, 20, 49), (DOWN, 21, 50)]:
    EXPECTED[f"0x{arrow:x}-0x{OPTION_ARROW:x}"] = (select, "")
    EXPECTED[f"0x{arrow:x}-0x{CTRL_SHIFT_ARROW:x}"] = (resize, "")

SETTINGS = {
    "Name": "Terminator",
    "Guid": GUID,
    "Dynamic Profile Parent Name": "Default",
    "Custom Directory": "Recycle",
    "Prompt Before Closing 2": 0,
    "Unlimited Scrollback": True,
    "Option Key Sends": 2,
    "Use Separate Colors for Light and Dark Mode": False,
    "Normal Font": "Monaco 14",
    "Columns": 120,
    "Rows": 38,
}


def main(path):
    with open(path, encoding="utf-8") as f:
        profiles = json.load(f)["Profiles"]
    errors = []
    if len(profiles) != 1:
        errors.append(f"应只有 1 个配置，实际 {len(profiles)} 个")
    profile = profiles[0]
    for key, value in SETTINGS.items():
        if profile.get(key) != value:
            errors.append(f"{key}：期望 {value!r}，实际 {profile.get(key)!r}")
    keymap = profile.get("Keyboard Map", {})
    for key, (action, text) in EXPECTED.items():
        entry = keymap.get(key)
        if entry is None:
            errors.append(f"缺少快捷键 {key}")
        elif (entry.get("Action"), entry.get("Text")) != (action, text):
            errors.append(f"{key}：期望 {(action, text)}，实际 {(entry.get('Action'), entry.get('Text'))}")
    for key in keymap.keys() - EXPECTED.keys():
        errors.append(f"多余的快捷键 {key}")
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    print(f"OK：{len(EXPECTED)} 个快捷键，{len(SETTINGS)} 项设置")


if __name__ == "__main__":
    main(sys.argv[1])
