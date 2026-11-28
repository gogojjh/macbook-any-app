# CLAUDE.md

自用的 macOS 小工具合集，介绍见 README.md。

## 约定

- 与用户交流、代码注释、脚本输出、文档都用中文。
- 工具要轻量：优先原生实现（Swift/AppKit），不引入 Electron 这类重型依赖，空闲时尽量不占资源。
- 不改系统和其他程序的默认设置。需要接入时只做“加入”（例如加入“打开方式”），改动用户配置文件前先备份，安装脚本要能重复运行。
- 不扩大范围：只做用户要求的事，额外的想法先提出来再做。
- 新工具或较大的改动先写设计规格 `docs/superpowers/specs/YYYY-MM-DD-<主题>-design.md`，确认后写实施计划 `docs/superpowers/plans/`，再实现。`docs/superpowers/` 只留在本地，已加入 .gitignore，不上传。
- AiEar 和 Peek 按开发阶段编版本号（0.x.0）。完成一个新阶段时，把 `Resources/Info.plist` 的 `CFBundleShortVersionString` 加一，并在该工具 README 的“版本”一节加一行。构建时间、git 提交和 `CFBundleVersion`（提交数）由 `build-app.sh` 写入，不用手改。
- 发布时（打包安装、推送、写发布说明或 GitHub Release）都要带上开发者署名和版本号：`Info.plist` 的 `NSHumanReadableCopyright` 是“© 年份 James Jiao”，“关于”窗口显示“开发者：James Jiao（使用 Claude 开发）”和当前版本号，发布说明里写明开发者和版本号，例如“AiEar 0.2.0 · © 2026 James Jiao”。新加的工具也照此设置。
- 只在用户要求时提交或推送。远程 origin 走 SSH 443 端口（`ssh.github.com:443`），主分支是 main。

## Peek

- Swift Package（swift-tools 6.0，macOS 14）。`PeekCore` 放不依赖界面的逻辑并有单元测试，`Peek` 是 AppKit 界面。
- 测试：`Peek/scripts/test.sh`（Command Line Tools 下需要显式指定 Swift Testing 插件路径，脚本已处理）。
- 打包安装：`Peek/scripts/build-app.sh --install`，生成 `Peek/build/Peek.app` 并复制到 `/Applications`。
- `Peek/linux/`：Ubuntu 桌面版（Python + GTK4）和 `peek` 命令，测试 `python3 -m unittest discover Peek/linux/tests`。
- `Peek/remote/`：远程打开。`peekremote.py` 两端共用，`peek_agent.py` 是 Mac 上的 LaunchAgent `local.peek.agent`，端口 52741，口令在 `~/.config/peek/token`。测试 `python3 -m unittest discover Peek/remote/tests`。
- macOS 自带的 rsync 不支持 `--chmod`，复制到远程用 scp 再 chmod。

## AiEar

- Swift Package（swift-tools 6.0，macOS 14）。`AiEarCore` 放不依赖界面的逻辑并有单元测试，`AiEarEngine` 调用 sherpa-onnx，`AiEar` 是 AppKit 菜单栏程序。
- 先运行 `AiEar/scripts/fetch-deps.sh` 下载 sherpa-onnx 动态库（到 `AiEar/Vendor/`，不进 git）和 X-ASR 模型（到 `~/Library/Application Support/AiEar/models/`）。模型固定用 2026-06-03 的普通话和英文 int8 版本，不支持粤语，会在中文标点后加空格（由 `TextNormalizer.tidySpaces` 去掉），数字输出为汉字（由 `ChineseNumbers` 转换，没用官方的 itn_zh_number.fst，因为它会把“一下”“统一”也转掉）。
- 测试：`AiEar/scripts/test.sh`。识别测试没有模型时自动跳过，可以用 `AIEAR_MODEL_DIR` 指定模型目录。
- 打包安装：`AiEar/scripts/build-app.sh --install`。有自签名证书“AiEar Local”时用它签名，否则临时签名，重新编译后要重新打开辅助功能权限。
- Command Line Tools 下 SwiftUI 的宏（`@State` 等）无法编译，界面用 AppKit 写。

## iterm2

- `iterm2/terminator.json` 是 Dynamic Profile，改完先运行 `python3 -I iterm2/check_profile.py iterm2/terminator.json` 校验。
- `install.sh` 要求 iTerm2 已退出，否则 iTerm2 退出时会覆盖偏好设置。
