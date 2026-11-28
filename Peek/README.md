# Peek

Swift 编写的看图和看视频程序，体积小、占用少，可以从访达的“打开方式”中选用。另有 Ubuntu 桌面版，也能在 ssh 终端里用 Mac 上的 Peek 打开远程主机的文件。

## 功能

目前支持：

- 图片格式 JPEG、PNG、HEIC/HEIF、WebP、TIFF、BMP、GIF，视频格式 MP4、MOV、M4V。
- ←/→ 切换同一文件夹的图片和视频，↑/↓ 缩放，`0` 适合窗口，`1` 实际大小，`f` 全屏。
- 底部缩略图条（`t`），右侧信息面板（`i`）显示尺寸、大小、拍摄时间和相机参数等 EXIF 信息。
- 播放 GIF、动态 PNG 和 WebP 动图，播放视频，空格暂停，可以快进和快退 5 秒。
- 旋转、翻转并保存。JPEG、HEIC、TIFF 只改 EXIF 方向标记，不重新压缩。PNG、BMP 等单帧图片按旋转后的像素重新保存。
- 重命名、移到废纸篓、在访达中显示、拷贝图片。
- 文件夹里增删文件时自动刷新。
- Ubuntu 桌面版（Python + GTK4）有相同的浏览、缩放、缩略图条、信息面板和快捷键。
- 在 ssh 终端里用 Mac 上的 Peek 打开 Linux 主机的文件，见下文。

暂不支持：

- RAW、SVG、PDF、PSD 等格式，以及 MKV、AVI、WebM 等系统播放器不能直接解码的视频。
- 保存动图的旋转（会丢帧），Mac 版也不能保存 WebP 的旋转（系统无法写回 WebP），Ubuntu 版不能保存 HEIC 的旋转。
- 裁剪、调色、标注等编辑功能。
- 幻灯片自动播放。
- 远程打开时在 Mac 上做的旋转保存、重命名和删除只改 Mac 上的缓存副本，不会写回远程主机。

## 版本

菜单栏“Peek → 关于 Peek”可以看到当前版本号、构建时间和对应的 git 提交。

| 版本 | 日期 | 内容 |
|---|---|---|
| 0.3.0 | 2026-11-26 | Ubuntu 桌面版，在 ssh 终端里用 Mac 上的 Peek 打开远程文件 |
| 0.2.0 | 2026-11-26 | 默认适合窗口，播放动图和视频，快进快退，拖动画面移动窗口 |
| 0.1.0 | 2026-11-25 | 首个版本：看图、缩放、缩略图条、信息面板、旋转翻转保存、重命名和删除 |

## 要求

- macOS 14 以上。
- Xcode 或 Command Line Tools。没有的话先运行 `xcode-select --install`。
- 远程打开和 Ubuntu 桌面版另需：能用 ssh 免密登录、写在 `~/.ssh/config` 里的 Linux 主机。

## 安装（Mac）

先按[总说明](../README.md#1-下载代码)把代码下载下来，以下命令都在仓库根目录运行。

```bash
Peek/scripts/build-app.sh --install
```

装好后在访达里右键图片或视频，选“打开方式 → Peek”。Peek 不会改成默认程序，想设为默认请在“显示简介”里自己改。

## 在 ssh 终端里用 Mac 打开远程文件（可选）

从 Mac 的 iTerm2 或 VS Code ssh 登录 Linux 主机后，运行 `peek 图片或文件夹`，文件会在 Mac 的 Peek 中打开，同一文件夹的其他文件在后台同步。原理是 ssh 的 `RemoteForward` 把远程端口转发到 Mac 上常驻的 `peek-agent`，用共享口令验证。

1. 在 Mac 上安装 Peek、`peek-agent` 和 ssh 端口转发。脚本会先备份 `~/.ssh/config`，主机名是 `~/.ssh/config` 里的名字，可以写多个：

   ```bash
   Peek/remote/install-mac.sh 主机名
   ```

2. 把 `peek` 命令和 Ubuntu 桌面版装到远程主机：

   ```bash
   Peek/linux/install.sh 主机名
   ```

3. 重新 ssh 登录（VS Code 里重新连接），然后在远程运行 `peek 文件`。加 `--local` 则在 Ubuntu 桌面上打开。

Ubuntu 桌面版用 Python + GTK4 编写，只加入文件的“打开方式”，不改默认程序。安装脚本会检查依赖，缺少时提示用 `sudo apt install` 安装哪些包，这一步需要你自己在远程主机上运行。

## 更新

```bash
git pull
```

再重新运行用过的安装命令。安装脚本都可以重复运行。

## 卸载

- Mac 上的 Peek：删除 `/Applications/Peek.app`。
- Mac 上的远程打开：

  ```bash
  launchctl bootout gui/$(id -u)/local.peek.agent
  ```

  然后删除 `~/Library/LaunchAgents/local.peek.agent.plist`、`~/Library/Application Support/Peek` 和 `~/.config/peek`，并去掉 `~/.ssh/config` 里含 `52741` 的 `RemoteForward` 行（也可以用安装时生成的 `~/.ssh/config.peek-backup-*` 恢复）。
- 远程主机：删除 `~/.local/bin/peek`、`~/.local/share/peek`、`~/.local/share/applications/local.peek.Peek.desktop` 和 `~/.config/peek`。

## 测试

```bash
Peek/scripts/test.sh
```

```bash
python3 -m unittest discover Peek/linux/tests
```

```bash
python3 -m unittest discover Peek/remote/tests
```
