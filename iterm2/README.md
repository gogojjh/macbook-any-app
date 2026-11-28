# iTerm2 Terminator 配置

让 iTerm2 用起来接近 Ubuntu 的 Terminator：分屏、切换窗格、广播输入都用 Terminator 的快捷键，同时保留 ⌘C、⌘V 等 Mac 习惯。

配置以 iTerm2 的 Dynamic Profile 方式安装，删除 JSON 文件即可撤销，不改动原有的 Default 配置。

## 功能

目前支持：

- Terminator 的常用快捷键：分屏、关闭窗格、新建标签、窗格最大化、切换和调整窗格、广播输入、复制粘贴、查找，完整列表见下文“快捷键”。
- ⌘C、⌘V 等 Mac 原有快捷键照常可用。
- 选中即复制、焦点跟随鼠标、新窗格沿用当前目录。

暂不支持：

- Terminator 的布局（Layouts）保存和恢复，以及把终端分组后只向某一组广播。广播只能发到当前标签的全部窗格。
- Terminal.app 等其他终端程序。

## 要求

- 已安装 iTerm2（在 3.7.9 上验证过）。

## 安装

先按[总说明](../README.md#1-下载代码)把代码下载下来。用 ⌘Q 退出 iTerm2，再在仓库根目录运行：

```bash
iterm2/install.sh
```

iTerm2 退出时会把内存里的设置写回偏好文件，所以脚本要求 iTerm2 已退出，否则拒绝执行。脚本依次完成：

1. 校验 `terminator.json`。
2. 把 iTerm2 的偏好设置备份到 `iterm2/backup/`（不进 git）。
3. 把 `terminator.json` 复制到 `~/Library/Application Support/iTerm2/DynamicProfiles/`。
4. 把 Terminator 设为默认配置，并打开“焦点跟随鼠标”和“选中即复制”。

重新打开 iTerm2，新窗口就会使用 Terminator 配置。

## 快捷键

| 快捷键 | 功能 |
|---|---|
| ⌃⇧E | 左右分屏 |
| ⌃⇧O | 上下分屏 |
| ⌃⇧W | 关闭当前窗格 |
| ⌃⇧T | 新建标签 |
| ⌃⇧X | 当前窗格最大化或还原 |
| ⌥ + 方向键 | 切换到相邻窗格 |
| ⌃⇧ + 方向键 | 调整窗格大小 |
| ⌃⇧N / ⌃⇧P | 下一个或上一个窗格 |
| ⌥A | 广播输入到当前标签的所有窗格 |
| ⌥O | 关闭广播，只输入到当前窗格 |
| ⌃⇧C / ⌃⇧V | 复制 / 粘贴 |
| ⌃⇧F | 查找 |

⌘C、⌘V、⌘T、⌘W 等 iTerm2 原有快捷键保持不变。⌥ + 方向键在命令行里原本用来按单词移动光标，现在改为切换窗格，按单词移动请用 ⌥B / ⌥F。

## 外观与行为

- Monaco 14 号字体，始终深色，窗口默认 120 列 × 38 行。
- 滚动记录不设上限。
- 选中文字自动复制到剪贴板，焦点跟随鼠标。
- 新窗格和新标签沿用当前目录。
- 关闭只剩一个窗格的标签时不弹确认框。

## 撤销

先用 ⌘Q 退出 iTerm2，再在仓库根目录运行：

```bash
rm ~/Library/Application\ Support/iTerm2/DynamicProfiles/terminator.json
```

```bash
defaults import com.googlecode.iterm2 "$(ls iterm2/backup/com.googlecode.iterm2.*.plist | head -1)"
```

第二条命令用第一次安装前的备份恢复全部偏好设置。备份文件名里的时间戳按字母顺序排列，`head -1` 取到的就是最早的一份。如果只想换回原来的默认配置而保留其他改动，不运行第二条命令，改为在 iTerm2 的“Settings → Profiles”里选中原来的配置（通常叫 Default），点“Other Actions… → Set as Default”。

## 修改配置

改完 `terminator.json` 后先校验：

```bash
python3 -I iterm2/check_profile.py iterm2/terminator.json
```
