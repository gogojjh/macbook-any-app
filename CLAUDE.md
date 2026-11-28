# CLAUDE.md

自用的 macOS 小工具合集，介绍见 README.md。

## 约定

- 与用户交流、代码注释、脚本输出、文档都用中文。
- 工具要轻量：优先原生实现（Swift/AppKit），不引入 Electron 这类重型依赖，空闲时尽量不占资源。
- 不改系统和其他程序的默认设置。需要接入时只做“加入”（例如加入“打开方式”），改动用户配置文件前先备份，安装脚本要能重复运行。
- 不扩大范围：只做用户要求的事，额外的想法先提出来再做。
- 新工具或较大的改动先写设计规格 `docs/superpowers/specs/YYYY-MM-DD-<主题>-design.md`，确认后写实施计划 `docs/superpowers/plans/`，再实现。
- 只在用户要求时提交或推送。远程 origin 走 SSH 443 端口（`ssh.github.com:443`），主分支是 main。

## Peek

- Swift Package（swift-tools 6.0，macOS 14）。`PeekCore` 放不依赖界面的逻辑并有单元测试，`Peek` 是 AppKit 界面。
- 测试：`Peek/scripts/test.sh`（Command Line Tools 下需要显式指定 Swift Testing 插件路径，脚本已处理）。
- 打包安装：`Peek/scripts/build-app.sh --install`，生成 `Peek/build/Peek.app` 并复制到 `/Applications`。
- `Peek/linux/`：Ubuntu 桌面版（Python + GTK4）和 `peek` 命令，测试 `python3 -m unittest discover Peek/linux/tests`。
- `Peek/remote/`：远程打开。`peekremote.py` 两端共用，`peek_agent.py` 是 Mac 上的 LaunchAgent `local.peek.agent`，端口 52741，口令在 `~/.config/peek/token`。测试 `python3 -m unittest discover Peek/remote/tests`。
- macOS 自带的 rsync 不支持 `--chmod`，复制到远程用 scp 再 chmod。

## iterm2

- `iterm2/terminator.json` 是 Dynamic Profile，改完先运行 `python3 -I iterm2/check_profile.py iterm2/terminator.json` 校验。
- `install.sh` 要求 iTerm2 已退出，否则 iTerm2 退出时会覆盖偏好设置。
