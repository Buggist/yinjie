# Source availability and release compliance

This document identifies the source used to build Yinjie and the obligations that
apply to distributed binaries. It is engineering documentation, not legal advice.

## Original application

The repository at the corresponding Git tag is the complete source for Yinjie's
original Python code, interface assets, tests and build scripts. It is licensed
under the [MIT License](LICENSE).

Author: Zihe Liu (`buggist`), poropie@foxmail.com
Repository: https://github.com/buggist/yinjie

A source-only archive can be generated from a clean checkout:

```powershell
git archive --format=zip --output=dist/yinjie-source.zip HEAD
```

Do not add user audio, `dist/`, local FFmpeg binaries or `tools/InnoSetup/` to Git.

## Runtime components

| Component | Version | License | Shipped in the package | Source |
|---|---:|---|---|---|
| Python | 3.12.4 | PSF License | Yes (frozen runtime) | https://www.python.org/downloads/release/python-3124/ |
| PySide6 / Qt | 6.10.3 | LGPL-3.0-only | Yes (dynamic DLLs) | https://code.qt.io/cgit/pyside/pyside-setup.git/ and https://download.qt.io/official_releases/qt/6.10/6.10.3/single/ |
| PyInstaller | 6.16.0 | GPL-2.0-or-later with Bootloader Exception | Yes (bootloader) | https://github.com/pyinstaller/pyinstaller |
| FFmpeg | 8.0.1 tested | GPL-3.0-only | **No** | https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz |
| Rubber Band | Bundled in FFmpeg build | GPL-2.0-or-later | **No** | https://breakfastquay.com/rubberband/ |

Exact dependency pins are in `requirements.txt` and `requirements-dev.txt`.

## FFmpeg is an external engine

Since 1.1.0 the installer and the portable archive contain no `ffmpeg.exe`. Yinjie
locates an FFmpeg the user already has, or downloads it themselves, and refuses any
build that was not compiled with the `rubberband` filter (see
`engine_candidates()` and `_has_pitch_filter()` in `src/audio_engine.py`).

This removes the GPLv3 Complete Corresponding Source obligation from Yinjie's own
release: the project neither distributes nor copies any FFmpeg binary.

Search order, first usable match wins:

1. the path chosen in the interface (stored in `QSettings`);
2. the `YINJIE_FFMPEG` environment variable;
3. `ffmpeg.exe` next to `音阶.exe`;
4. `tools/ffmpeg.exe` next to `音阶.exe` and inside `_internal/tools/`;
5. `ffmpeg` on `PATH`.

`tools/prepare_ffmpeg.ps1` downloads FFmpeg 8.0.1 essentials **for development only**
(tests, and the packaged self-test that drops the binary next to the frozen EXE).
Its archive URL and SHA-256 are pinned there; the extracted executable used for
testing has SHA-256
`5af82a0d4fe2b9eae211b967332ea97edfc51c6b328ca35b827e73eac560dc0d`.
`tools/build.ps1` and CI both fail the build if any `ffmpeg.exe` survives inside the
packaged tree.

## Qt / LGPL distribution

The application uses unmodified Qt DLLs from PySide6. Releases must preserve the
Qt license notices and allow replacement of the Qt libraries. The build does not
strip or statically link Qt. The `licenses/` directory and
`THIRD_PARTY_NOTICES.txt` are included automatically in both package formats.

If Qt is upgraded, update this document, the license bundle and the package
self-test together.

## User content

Yinjie does not include music files. Audio supplied by a user, and audio produced
by the tool, are not relicensed by the project. Users are responsible for having
the right to process and share their audio.
