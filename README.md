<div align="center">

# 音阶 · Yinjie

**本地、批量、不改变节奏的音乐升降调工具**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform: Windows x64](https://img.shields.io/badge/platform-Windows%20x64-6C5CE7.svg)](https://github.com/buggist/yinjie/releases)
[![Release: 1.1.0](https://img.shields.io/badge/release-1.1.0-4C8A70.svg)](https://github.com/buggist/yinjie/releases/latest)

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

打开 [Releases 页面](https://github.com/buggist/yinjie/releases/latest)：

- **安装版** `yinjie-1.1.0-setup.exe`：开始菜单、可选桌面快捷方式、卸载入口。
- **免安装版** `yinjie-1.1.0-portable.zip`：解压整个文件夹后运行 `音阶-portable/音阶.exe`。不要只复制 EXE，它需要同目录的 `_internal`。
- `yinjie-1.1.0-source.zip`：与标签一致的源码包；`SHA256SUMS.txt`：三个包的校验值。

附件名用 ASCII 是因为 GitHub 会把 Release 附件名里的非 ASCII 字符直接去掉；包内的程序与
目录仍然是中文（`音阶.exe`、`音阶-portable`）。

### 第一步：准备 FFmpeg

音阶调用 FFmpeg 的 `rubberband` 滤镜完成升降调。**安装包不含 FFmpeg**——FFmpeg 是
GPLv3 程序，随包分发就得同时提供它的完整对应源码，所以这一步交给使用者，项目本身
保持干净的 MIT。

任选一种，音阶会自动按顺序查找：

1. 已经装过 FFmpeg：直接用它，`PATH` 里的 `ffmpeg` 也能被找到。
2. 最省事：从 <https://www.gyan.dev/ffmpeg/builds/> 下载
   `ffmpeg-release-essentials.zip`，解压后把 `bin\ffmpeg.exe` 放到 `音阶.exe` 同一个文件夹。
3. 放在别处：打开音阶，点击右上角的“未找到处理引擎 · 点击设置”，选中你的 `ffmpeg.exe`。

音阶会检查这个 FFmpeg 是否真的带 `rubberband` 滤镜——不是每个构建都编入了它。如果不带，
界面会当场说明原因，不会让你等到转换失败才发现。本项目按 gyan.dev 的
`ffmpeg-release-essentials.zip`（FFmpeg 8.0.1）验证过。

### 使用步骤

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

# 下载并校验开发用 FFmpeg 到 tools/ffmpeg.exe（跑测试和成品自检需要）
powershell -ExecutionPolicy Bypass -File tools\prepare_ffmpeg.ps1

python -X utf8 src\main.py
```

`prepare_ffmpeg.ps1` 默认固定 FFmpeg 8.0.1 Windows essentials 构建及其 SHA-256，
只放在被 `.gitignore` 排除的 `tools/ffmpeg.exe`。也可以使用自己构建的 FFmpeg，但必须
启用 `rubberband`、`libmp3lame`、`aac`、`libvorbis`、`libopus` 和 `wmav2`。

## 构建与测试

```powershell
python -m pip install -r requirements-dev.txt

# 运行音频算法、引擎查找、格式和界面拖放测试
python -X utf8 -m unittest discover -s tests -v

# 构建免安装版 + 安装版
powershell -ExecutionPolicy Bypass -File tools\build.ps1

# 只构建免安装版
powershell -ExecutionPolicy Bypass -File tools\build.ps1 -SkipInstaller
```

构建结果位于 `dist/`。`tools/verify_delivery.py` 会清空 `PATH`、`PYTHONPATH` 等开发环境
变量，把 FFmpeg 临时放到 `音阶.exe` 旁边，再以离屏方式运行冻结程序自检，最后删除它并
确认打包目录里没有任何 `ffmpeg.exe`。

发布之后用 `python -X utf8 tools\check_published_release.py` 复验线上产物：它下载 Release
附件、逐个核对 `SHA256SUMS.txt`、确认免安装包里不含 `ffmpeg.exe`，并分别在没有 FFmpeg 和
把 FFmpeg 放到程序同目录两种情况下跑一遍冻结自检。

推送 `v*` 标签会触发 `release.yml`：在 Windows runner 上重新构建，并把安装版、免安装版、
源码包和校验值发布到该 Release 的附件里。

## 实现说明

- `src/main.py`：PySide6 原生界面、拖放、队列与后台转换线程。
- `src/audio_engine.py`：FFmpeg 查找与能力校验、命令构造、进度、停止和输出时长校验。
- `tests/`：已知频率、节拍周期、全部格式、引擎查找、文件夹拖放和异步队列测试。
- `tools/`：开发用 FFmpeg 准备、图标生成、构建与成品自检脚本。

升降调使用 `rubberband=tempo=1.0:pitch=2^(n/12)`。处理前补齐预读样本，处理后按原时长裁齐，避免瞬态较多音乐的尾部截断。输出后会再次读取时长，超过容差则判为失败。

## 已知限制

- 当前只提供 Windows x64 版本。
- 需要使用者自行准备 FFmpeg；程序不会自动联网下载。
- 每个文件使用第一条音轨；不处理视频、封面图和多音轨专辑。
- 有损格式会重新编码；极高音高变化可能产生可听见的相位或瞬态伪影。
- “节奏不变”指速度与节拍周期不改变，不保证每个瞬态与原始采样逐点对齐。
- 不支持云端队列、音频试听或逐文件独立音高设置。

## 隐私

应用没有网络请求、账号系统、统计或崩溃上传。音频、输出文件和设置均保留在本机。FFmpeg 以本地子进程方式运行。

## 许可证

- 音阶自身源码、文档和原创图标：[MIT License](LICENSE)。
- Qt / PySide6：动态链接，采用 LGPL-3.0-only。
- FFmpeg / Rubber Band：GPLv3，**不由本项目分发**，由使用者自行安装。
- PyInstaller bootloader：GPL-2.0-or-later with Bootloader Exception。

完整组件版本、来源和许可证见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)；为何不打包 FFmpeg 见 [SOURCE.md](SOURCE.md)。用户音频和转换结果不会因使用本工具而自动适用 GPL。

---

## English

**Yinjie** is a local Windows desktop tool for batch pitch shifting without changing tempo. It supports multi-file and recursive folder drag-and-drop, a −12 to +12 semitone queue, and WAV, MP3, FLAC, M4A, AAC, OGG, OPUS, WMA and AIFF output.

**FFmpeg is not bundled.** Pitch shifting runs through FFmpeg's `rubberband`
filter, and redistributing an FFmpeg binary would require publishing its complete
GPLv3 corresponding source. Yinjie instead locates an FFmpeg you already have —
a saved choice, the `YINJIE_FFMPEG` variable, `ffmpeg.exe` next to `音阶.exe`, or
`ffmpeg` on `PATH` — and rejects any build compiled without `rubberband`. Download
`ffmpeg-release-essentials.zip` from <https://www.gyan.dev/ffmpeg/builds/> and drop
`bin\ffmpeg.exe` beside `音阶.exe`, or point the app at it from the engine button.

The original application is [MIT-licensed](LICENSE). Qt is dynamically linked under LGPL-3.0-only; FFmpeg/Rubber Band stays the user's own GPLv3 install. See [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) and [SOURCE.md](SOURCE.md).

To run from source on Windows x64 with Python 3.12:

```powershell
python -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File tools\prepare_ffmpeg.ps1
python -X utf8 src\main.py
```

Run tests with `python -X utf8 -m unittest discover -s tests -v`. Build with `tools\build.ps1`. Pushing a `v*` tag publishes the installer, portable archive and source archive as Release assets. No audio is uploaded; the application has no telemetry.
