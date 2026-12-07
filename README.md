# macbook-any-app

一组 macOS 小工具，追求轻量、原生、不打扰系统原有设置。各个工具相互独立，只装需要的就行。代码以 [MIT 许可](LICENSE)开源，欢迎使用，也欢迎在此基础上自己开发。

| 工具 | 说明 | 安装说明 |
|---|---|---|
| AiEar | 按住 Fn 说话，松开后把识别出的文字写到光标处，本机离线识别普通话和英文 | [AiEar/README.md](AiEar/README.md) |
| Peek | 看图和看视频的 macOS 原生程序，另有 Ubuntu 桌面版，也能在 ssh 终端里用 Mac 上的 Peek 打开远程文件 | [Peek/README.md](Peek/README.md) |
| iTerm2 Terminator 配置 | 让 iTerm2 用起来接近 Ubuntu 的 Terminator：分屏、切换窗格、广播输入 | [iterm2/README.md](iterm2/README.md) |
| LifeCompound | 人生复利计算器。在 Claude 里口述一个选择和几个选项，给出每个选项 1 到 10 年后的期望和区间，并把做过的选择累计成可以复盘的总分 | [LifeCompound/README.md](LifeCompound/README.md) |

## 功能一览

各工具的完整功能清单见各自 README 的“功能”一节，这里只列要点。

| 工具 | 目前支持 | 暂不支持 |
|---|---|---|
| AiEar | 普通话、英文和中英混说，自动加标点，转简体，中文数字转阿拉伯数字，替换表，离线识别，说话时浮窗实时预览 | 粤语和其他语言，随说随写进输入框，换 Fn 以外的按键，Intel Mac |
| Peek | JPEG、PNG、HEIC、WebP、TIFF、BMP、GIF 和 MP4、MOV、M4V，缩略图条，EXIF 面板，旋转翻转保存，重命名，删除，Ubuntu 版，ssh 远程打开 | RAW、SVG、PDF 等格式，MKV、WebM 等视频，裁剪调色等编辑，远程修改写回 |
| iTerm2 配置 | Terminator 的分屏、切换、最大化、广播输入等快捷键，保留 Mac 原有快捷键 | Terminator 的布局保存和分组广播，其他终端程序 |
| LifeCompound | 八个指标统一成一把尺子，一次性、持续、复利三种影响，模拟给出期望和区间，带来源和有效期的参数库，对账校准，累计总分和没走的路，像素风格的人生路线网页 | 不经过 Claude 的独立界面，自动抓取行情，投资建议，多人共用 |

## 安装

需要 macOS 14 以上和 Xcode 或 Command Line Tools（没有的话先运行 `xcode-select --install`）。AiEar 只支持 Apple 芯片的 Mac。以下命令都在“终端”App 里运行。

### 1. 下载代码

```bash
git clone git@github.com:gogojjh/macbook-any-app.git && cd macbook-any-app
```

如果网络挡了 22 端口（报 `Connection refused` 或超时），改用 443 端口：

```bash
git clone ssh://git@ssh.github.com:443/gogojjh/macbook-any-app.git && cd macbook-any-app
```

没有配置 GitHub 的 SSH 密钥时用 HTTPS：

```bash
git clone https://github.com/gogojjh/macbook-any-app.git && cd macbook-any-app
```

### 2. 安装需要的工具

下面是每个工具的安装命令，都在仓库根目录运行。权限设置、可选功能、更新和卸载见各自的安装说明。

**AiEar**（[安装说明](AiEar/README.md)）：先下载动态库和约 140 MB 的识别模型，再编译安装。装完到“系统设置 → 隐私与安全性 → 辅助功能”打开 AiEar，第一次说话时允许使用麦克风。

```bash
AiEar/scripts/fetch-deps.sh
```

```bash
AiEar/scripts/build-app.sh --install
```

**Peek**（[安装说明](Peek/README.md)）：装完在访达里右键文件，选“打开方式 → Peek”。在 ssh 终端里打开远程文件的功能另需两步，见安装说明。

```bash
Peek/scripts/build-app.sh --install
```

**iTerm2 Terminator 配置**（[安装说明](iterm2/README.md)）：先用 ⌘Q 退出 iTerm2 再运行，快捷键表也在安装说明里。

```bash
iterm2/install.sh
```

**LifeCompound**（[安装说明](LifeCompound/README.md)）：需要 python3 和 Claude Code 或 Claude 桌面应用，不用编译，在别的系统上也能用。装完新开一个 Claude 会话，说“初始化人生复利计算器”。

```bash
LifeCompound/install.sh
```

### 3. 更新

```bash
git pull
```

然后重新运行上一步里用过的安装命令。安装脚本都可以重复运行。

## 让 AI agent 帮你安装

Claude Code、Codex 这类在终端里运行的编程 agent 可以替你下载代码、检查环境、编译和安装。系统设置里的权限开关和弹窗只能由你自己点，agent 会在这些地方停下来告诉你怎么做。

1. 打开“终端”App，进入想放代码的文件夹，例如 `cd ~/Documents`，然后启动 agent，例如运行 `claude`。如果要装 iTerm2 配置，请在“终端”App 而不是 iTerm2 里启动 agent，因为安装时 iTerm2 必须退出。

2. 把下面这段话发给 agent，第一行换成你要装的工具，可以写多个：

   ```text
   请帮我安装 macbook-any-app 里的 AiEar。
   1. 如果当前文件夹里没有 macbook-any-app，用 git clone https://github.com/gogojjh/macbook-any-app.git 下载，已经有了就进去运行 git pull。
   2. 先读仓库根目录的 README.md，再读这个工具文件夹里的 README.md，按“要求”一节检查环境，按“安装”一节逐条运行命令。
   3. 每一步之前告诉我要做什么。要下载大文件、修改 ~/.ssh/config 或者需要 sudo 时，先停下来等我同意。
   4. 需要我在系统设置里打开权限、退出某个程序或者在弹窗里点按钮时，停下来告诉我具体怎么点，等我说做好了再继续。
   5. 装好后检查程序是否在运行，并告诉我怎么试用。
   ```

3. 按 agent 的提示完成需要你亲自做的步骤：

   | 工具 | 需要你亲自做的 |
   |---|---|
   | AiEar | 同意下载约 140 MB 的模型，在系统设置里打开辅助功能，第一次说话时允许使用麦克风 |
   | Peek | 只装 Mac 版时不需要。远程打开时告诉 agent ssh 主机名，远程主机缺依赖时自己运行 `sudo apt install` |
   | iTerm2 配置 | 安装前用 ⌘Q 退出 iTerm2 |
   | LifeCompound | 安装时不需要。装完后在 Claude 会话里回答初始化的问题（年收入、储蓄率、钱放在哪儿），这些数字只存在你的电脑上 |

4. 以后想更新，对 agent 说“进入 macbook-any-app 运行 git pull，然后按各工具 README 的‘更新’一节重新安装我装过的工具”即可。

## 参与开发

欢迎 fork 后按自己的需要修改，也欢迎提 issue 报告问题或提 pull request。

- 开发约定写在 [CLAUDE.md](CLAUDE.md)：代码注释和文档用中文，优先原生实现，不改系统和其他程序的默认设置，安装脚本要能重复运行。用 AI agent 开发时它会自动读这个文件。
- 提交前运行改动涉及的测试，各工具的测试命令见各自 README 的“测试”一节。

## 许可

本仓库的代码以 [MIT 许可](LICENSE)发布，可以自由使用、修改和再发布，只需保留版权和许可声明。

AiEar 安装时下载的 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 动态库以 Apache-2.0 许可发布，识别模型不在本仓库里，使用时以模型发布方的许可为准。

## 目录

```
AiEar/                  语音输入，Swift 菜单栏程序
├── Sources/AiEarCore   不依赖界面的逻辑（Fn 手势、文字后处理、数字转换）
├── Sources/AiEarEngine sherpa-onnx 识别引擎
├── Sources/AiEar       AppKit 菜单栏程序
├── Tests/              单元测试和识别测试
└── scripts/            下载依赖、打包、图标、测试脚本
Peek/                   看图和看视频
├── Sources/PeekCore    不依赖界面的逻辑（文件夹、元数据、变换、保存）
├── Sources/Peek        AppKit 界面
├── Tests/              PeekCore 单元测试
├── linux/              Ubuntu 桌面版与 peek 命令
├── remote/             远程打开：协议、Mac 端 peek-agent、安装脚本
└── scripts/            打包、图标、测试脚本
LifeCompound/           人生复利计算器，Claude 技能加 Python 脚本
├── lifecompound/       计算脚本（抽样、资产、影响、模拟、账本、命令行、人生路线网页）
├── skill/              Claude 技能和命令入口 lc
├── defaults/           默认参数库和空白的个人资料
├── examples/           虚构的示例数据
└── tests/              单元测试
iterm2/                 iTerm2 配置与安装脚本
```

每个工具文件夹里的 README.md 是它的功能和安装说明。
