<div align="center">

# 音阶 · Yinjie

**本地、批量、不改变节奏的音乐升降调工具**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform: Windows x64](https://img.shields.io/badge/platform-Windows%20x64-6C5CE7.svg)
[![Release](https://img.shields.io/badge/version-1.0.0-4C8A70.svg)

**作者 / Author：[Zihe Liu](https://github.com/buggist) · [poropie@foxmail.com](mailto:poropie@foxmail.com)**

</div>

![音阶界面](docs/images/ui.png)

## 功能

- 文件选择器添加音频，或把多个文件、整个文件夹直接拖入窗口。
- 文件夹递归扫描，队列式批量转换，可停止当前任务。
- 以 **1 个半音**为步进，范围 **−12 到 +12**。
- 使用 FFmpeg Rubber Band，速度固定为 `1.0`，只改变音高。
- 输出保持原格式，同名文件自动追加序号，不覆盖原文件。
- 全部处理在本机完成，不上传音频，不包含广告或遥测。

### 支持格式

WAV、MP3、FLAC、M4A、AAC、OGG、OPUS、WMA、AIFF / AIF。

| 输入格式 | 输出编码 |
|---|---|
| WAV | 24-bit PCM |
| MP3 | 320 kbps MP3 |
| FLAC | FLAC，压缩级别 8 |
| M4A / AAC | 256 kbps AAC |
| OGG | Vorbis，质量 6 |
| OPUS | 192 kbps VBR |
| WMA | 192 kbps WMA v2 |
| AIFF / AIF | 24-bit PCM |

## 下载与使用

打开 GitHub 仓库的 [Releases 页面](https://github.com/buggist/yinjie/releases)：

- **安装版**：适合普通用户，包含开始菜单、可选桌面快捷方式和卸载入口。
- **免安装版**：解压整个文件夹后运行 `音阶-portable/音阶.exe`。不要只复制 EXE，它需要同目录的 `_internal`。

> 本项目目前优先公开源代码。Windows 二进制发布前，维护者需要完成 [SOURCE.md](SOURCE.md) 中记录的 FFmpeg 对应源码义务。

使用步骤：

1. 添加一个或多个音频，或拖入文件夹。
2. 设置升降调半音数。
3. 选择保存在原文件旁边，或指定输出文件夹。
4. 点击“开始转换”。完成后可点击“打开输出文件夹”。

正数升调，负数降调。例如 `+2` 升高两个半音，`-5` 降低五个半音。`0` 会按输出编码重新封装/编码，不是无损复制。

## 从源码运行

要求：Windows 10/11 x64、Python 3.12。

```powershell
git clone https://github.com/buggist/yinjie.git
cd yinjie

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# 下载并校验构建用 FFmpeg 到 tools/ffmpeg.exe
powershell -ExecutionPolicy Bypass -File tools\prepare_ffmpeg.ps1

python -X utf8 src\main.py
```

`prepare_ffmpeg.ps1` 默认固定 FFmpeg 8.0.1 Windows essentials 构建及其 SHA-256。也可以使用自己构建的 FFmpeg，但必须启用 `rubberband`、`libmp3lame`、`aac`、`libvorbis`、`libopus` 和 `wmav2`。

## 构建与测试

```powershell
python -m pip install -r requirements-dev.txt

# 运行音频算法、格式和界面拖放测试
python -X utf8 -m unittest discover -s tests -v

# 构建免安装版；本机已安装 Inno Setup 时同时构建安装版
powershell -ExecutionPolicy Bypass -File tools\build.ps1

# 只构建免安装版
powershell -ExecutionPolicy Bypass -File tools\build.ps1 -SkipInstaller
```

构建结果位于 `dist/`。`tools/verify_delivery.py` 会清空 `PATH`、`PYTHONPATH` 等开发环境变量，再运行冻结程序的离屏自检。

## 实现说明

- `src/main.py`：PySide6 原生界面、拖放、队列与后台转换线程。
- `src/audio_engine.py`：FFmpeg 探测、命令构造、进度、停止和输出时长校验。
- `tests/`：已知频率、节拍周期、全部格式、文件夹拖放和异步队列测试。
- `tools/`：FFmpeg 准备、图标生成、构建与成品自检脚本。

升降调使用 `rubberband=tempo=1.0:pitch=2^(n/12)`。处理前补齐预读样本，处理后按原时长裁齐，避免瞬态较多音乐的尾部截断。输出后会再次读取时长，超过容差则判为失败。

## 已知限制

- 当前只提供 Windows x64 版本。
- 每个文件使用第一条音轨；不处理视频、封面图和多音轨专辑。
- 有损格式会重新编码；极高音高变化可能产生可听见的相位或瞬态伪影。
- “节奏不变”指速度与节拍周期不改变，不保证每个瞬态与原始采样逐点对齐。
- 不支持云端队列、音频试听或逐文件独立音高设置。

## 隐私

应用没有网络请求、账号系统、统计或崩溃上传。音频、输出文件和设置均保留在本机。FFmpeg 以本地子进程方式运行。

## 许可证

- 音阶自身源码、文档和原创图标：[MIT License](LICENSE)。
- Qt / PySide6：动态链接，采用 LGPL-3.0-only。
- FFmpeg / Rubber Band：作为独立 GPLv3 程序随包分发。
- PyInstaller bootloader：GPL-2.0-or-later with Bootloader Exception。

完整组件版本、来源和许可证见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)；对应源码与发布要求见 [SOURCE.md](SOURCE.md)。用户音频和转换结果不会因使用本工具而自动适用 GPL。

---

## English

**Yinjie** is a local Windows desktop tool for batch pitch shifting without changing tempo. It supports multi-file and recursive folder drag-and-drop, a −12 to +12 semitone queue, and WAV, MP3, FLAC, M4A, AAC, OGG, OPUS, WMA and AIFF output.

The original application is [MIT-licensed](LICENSE). Qt is dynamically linked under LGPL-3.0-only; FFmpeg/Rubber Band is distributed as a separate GPLv3 program. See [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) and [SOURCE.md](SOURCE.md).

To run from source on Windows x64 with Python 3.12:

```powershell
python -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File tools\prepare_ffmpeg.ps1
python -X utf8 src\main.py
```

Run tests with `python -X utf8 -m unittest discover -s tests -v`. Build with `tools\build.ps1`. No audio is uploaded; the application has no telemetry.
