# mac-tools

自用的 macOS 小工具合集，追求轻量、原生、不打扰系统原有设置。

| 工具 | 说明 |
|---|---|
| [Peek](#peek) | 看图和看视频的 macOS 原生程序，另有 Ubuntu 桌面版，也能在 ssh 终端里用 Mac 上的 Peek 打开远程文件 |
| [iTerm2 Terminator 配置](#iterm2-terminator-配置) | 让 iTerm2 用起来接近 Ubuntu 的 Terminator：分屏、切换窗格、广播输入 |

## Peek

Swift 编写的看图程序，体积小、占用少，可以从访达的“打开方式”中选用。

- ←/→ 切换同一文件夹的图片和视频，↑/↓ 缩放，`0` 适合窗口，`1` 实际大小
- 底部缩略图条（`t`），右侧信息面板含 EXIF（`i`）
- 播放 GIF 和视频，旋转、翻转并保存，重命名，移到废纸篓
- 文件夹内容变化时自动刷新

### 安装（Mac）

需要 macOS 14 以上和 Xcode 或 Command Line Tools。

```bash
Peek/scripts/build-app.sh --install
```

运行测试：

```bash
Peek/scripts/test.sh
```

### 在 ssh 终端里用 Mac 打开远程文件

从 Mac 的 iTerm2 或 VS Code ssh 登录 Linux 主机后，运行 `peek 图片或文件夹`，文件会在 Mac 的 Peek 中打开，同一文件夹的其他文件在后台同步。原理是 ssh 的 `RemoteForward` 把远程端口转发到 Mac 上常驻的 `peek-agent`，用共享口令验证。

1. 在 Mac 上安装 Peek、`peek-agent` 和 ssh 端口转发（会先备份 `~/.ssh/config`）：

   ```bash
   Peek/remote/install-mac.sh 主机名
   ```

2. 把 `peek` 命令和 Ubuntu 桌面版装到远程主机：

   ```bash
   Peek/linux/install.sh 主机名
   ```

3. 重新 ssh 登录，然后在远程运行 `peek 文件`。加 `--local` 则在 Ubuntu 桌面上打开。

Ubuntu 桌面版用 Python + GTK4 编写，只加入文件的“打开方式”，不改默认程序。

## iTerm2 Terminator 配置

以 Dynamic Profile 方式安装，删除 JSON 文件即可撤销，不改动原有的 Default 配置。先退出 iTerm2，再运行：

```bash
iterm2/install.sh
```

快捷键表和撤销方法见 [实施计划](docs/superpowers/plans/2026-11-25-iterm2-terminator.md)。

## 目录

```
Peek/
├── Sources/PeekCore    不依赖界面的逻辑（文件夹、元数据、变换、保存）
├── Sources/Peek        AppKit 界面
├── Tests/              PeekCore 单元测试
├── linux/              Ubuntu 桌面版与 peek 命令
├── remote/             远程打开：协议、Mac 端 peek-agent、安装脚本
└── scripts/            打包、图标、测试脚本
iterm2/                 iTerm2 配置与安装脚本
docs/superpowers/       各工具的设计规格（specs）和实施计划（plans）
```
