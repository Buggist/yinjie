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

| Component | Version | License | Source |
|---|---:|---|---|
| Python | 3.12.4 | PSF License | https://www.python.org/downloads/release/python-3124/ |
| PySide6 / Qt | 6.10.3 | LGPL-3.0-only | https://code.qt.io/cgit/pyside/pyside-setup.git/ and https://download.qt.io/official_releases/qt/6.10/6.10.3/single/ |
| FFmpeg | 8.0.1 | GPL-3.0-only | https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz |
| Rubber Band | Bundled in FFmpeg build | GPL-2.0-or-later | https://breakfastquay.com/rubberband/ |
| PyInstaller | 6.16.0 | GPL-2.0-or-later with Bootloader Exception | https://github.com/pyinstaller/pyinstaller |

Exact dependency pins are in `requirements.txt` and `requirements-dev.txt`.
The Windows FFmpeg archive URL and SHA-256 are in `tools/prepare_ffmpeg.ps1`.
The extracted FFmpeg 8.0.1 executable used for the 1.0.0 build has SHA-256
`5af82a0d4fe2b9eae211b967332ea97edfc51c6b328ca35b827e73eac560dc0d`.

## FFmpeg binary releases

FFmpeg is an independent executable invoked by Yinjie. Its GPL obligations still
apply when the executable is redistributed.

The upstream FFmpeg tarball alone is **not necessarily the complete Corresponding
Source for a third-party static Windows build**. Such a build can also include
Rubber Band, codecs, libraries, patches, configure flags and toolchain-specific
build scripts.

Before attaching Windows binaries to a public release, the maintainer must do one
of the following:

1. Obtain and publish the complete matching source/build bundle from the FFmpeg
   builder; or
2. Build FFmpeg from source with recorded scripts and publish that exact source
   bundle alongside the binary; or
3. Do not redistribute the FFmpeg executable.

Until one of these is complete, publish the Yinjie source repository and source
archive only. Do not describe upstream homepages as a complete source bundle.

For every published FFmpeg binary, record:

- exact FFmpeg and dependency versions;
- binary SHA-256;
- source archive name and SHA-256;
- configure flags, patches and build scripts;
- a source location available to any third party.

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
