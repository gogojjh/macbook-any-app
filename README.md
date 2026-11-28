# mac-tools

自用的 macOS 小工具合集，追求轻量、原生、不打扰系统原有设置。

| 工具 | 说明 |
|---|---|
| [Peek](#peek) | 看图和看视频的 macOS 原生程序，另有 Ubuntu 桌面版，也能在 ssh 终端里用 Mac 上的 Peek 打开远程文件 |
| [AiEar](#aiear) | 按住 Fn 说话，松开后把识别出的文字写到光标处，本机离线识别普通话和英文 |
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

## AiEar

常驻菜单栏的语音输入程序，名字取“AI 的耳朵”之意，菜单栏图标是一只耳朵。识别用 X-ASR 模型在本机离线完成，不上传录音。支持普通话和英文，包括普通话里夹英文词，不支持粤语。

- 按住 Fn 超过 0.3 秒开始录音，松开后识别并写到光标处。录音中按 Esc 取消。
- 短按 Fn 照常切换输入法。
- 识别结果统一为简体，明显是数的中文数字转成阿拉伯数字（九点半 → 9点半，一千二百三十四 → 1234），“一下”“统一”“第一次”这类词保持汉字。
- 设置里的替换表用来纠正人名和术语。
- 程序启动时加载模型，之后常驻内存，占用约 410～500 MB。

### 安装

需要 Apple 芯片的 Mac、macOS 14 以上和 Xcode 或 Command Line Tools（没有的话先运行 `xcode-select --install`）。以下命令在“终端”App 里运行。

1. 下载代码并进入目录：

   ```bash
   git clone git@github.com:gogojjh/mac-tools.git && cd mac-tools
   ```

   如果网络挡了 22 端口（报 `Connection refused` 或超时），改用 443 端口：

   ```bash
   git clone ssh://git@ssh.github.com:443/gogojjh/mac-tools.git && cd mac-tools
   ```

2. 下载 sherpa-onnx 动态库和识别模型。动态库放在 `AiEar/Vendor/`，模型放在 `~/Library/Application Support/AiEar/models/`，压缩包约 140 MB，解压后约 175 MB。下载完会校验 SHA-256，已下载的部分会跳过：

   ```bash
   AiEar/scripts/fetch-deps.sh
   ```

3. 编译并安装到 `/Applications`，装完自动启动，菜单栏出现图标：

   ```bash
   AiEar/scripts/build-app.sh --install
   ```

4. 打开权限：
   - **辅助功能**：第一次启动会弹出提示，到“系统设置 → 隐私与安全性 → 辅助功能”打开 AiEar。打开后菜单栏图标从感叹号变成耳朵，不用重启。
   - **麦克风**：第一次按住 Fn 说话时系统会询问，选“允许”。

5. 在任意输入框里按住 Fn 说一句话，松开后文字出现在光标处，就装好了。

**更新**：`git pull` 后重新运行第 3 步。

**重新编译后要重新授权**：没有证书时打包脚本用临时签名，每次重新编译后都要到辅助功能里重新打开 AiEar（列表里的旧条目先用“−”删掉再加）。想省掉这一步，可以在“钥匙串访问 → 证书助理 → 创建证书”里建一个名为 `AiEar Local`、类型为“代码签名”的证书，打包脚本会自动用它签名。

**卸载**：退出 AiEar，删除 `/Applications/AiEar.app` 和 `~/Library/Application Support/AiEar`（模型和替换表都在这里），再到辅助功能和麦克风列表里删掉 AiEar。

运行测试：

```bash
AiEar/scripts/test.sh
```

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
AiEar/
├── Sources/AiEarCore   不依赖界面的逻辑（Fn 手势、文字后处理、数字转换）
├── Sources/AiEarEngine sherpa-onnx 识别引擎
├── Sources/AiEar       AppKit 菜单栏程序
├── Tests/              单元测试和识别测试
└── scripts/            下载依赖、打包、图标、测试脚本
iterm2/                 iTerm2 配置与安装脚本
docs/superpowers/       各工具的设计规格（specs）和实施计划（plans）
```
