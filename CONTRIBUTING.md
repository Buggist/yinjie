# Contributing

Thanks for helping improve Yinjie. Bug reports, documentation fixes, tests and
carefully scoped features are welcome.

## Ground rules

- Be respectful and assume good intent.
- Do not commit music, private recordings, account data, tokens or signed installers.
- Keep changes focused. A bug fix should not become an unrelated refactor.
- Preserve the core guarantees: local processing, tempo fixed at `1.0`, no source
  overwrite, and clear failure reporting.
- Do not add telemetry or network uploads without an explicit project decision.

## Development setup

Use Windows 10/11 x64 and Python 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
powershell -ExecutionPolicy Bypass -File tools\prepare_ffmpeg.ps1
python -X utf8 src\main.py
```

## Before opening a pull request

1. Run the full suite:

   ```powershell
   python -X utf8 -m unittest discover -s tests -v
   ```

2. If you changed audio processing, add an objective test for pitch, tempo,
   duration or format behavior. Do not rely only on a screenshot.
3. If you changed the interface, test the golden path and at least one edge case.
4. If you changed packaging, run `tools\build.ps1` and the frozen self-test.
5. Update README, third-party notices and source documentation when dependencies
   or distribution behavior changes.

## Style

- Follow the existing Python and Qt naming style.
- Keep GUI work on the main thread; conversion belongs in the worker.
- Validate external input at the file/FFmpeg boundary.
- Prefer deleting unused code to keeping compatibility shims.
- Comments should explain non-obvious constraints, not repeat the code.

## Dependency updates

FFmpeg, PySide6/Qt and PyInstaller affect licensing and binary compatibility.
FFmpeg is a development and runtime dependency only — it is never packaged, so an
FFmpeg upgrade changes tests and the engine capability check, not the license
bundle. A dependency update should include:

- updated pins and verified download hash where applicable;
- the full test suite;
- a frozen-app self-test;
- updated `THIRD_PARTY_NOTICES.txt`, `SOURCE.md` and license texts;
- a note in the pull request about any new runtime component.

## Release checklist

- [ ] Version updated consistently in source, installer and release title.
- [ ] Tests and frozen self-test pass.
- [ ] Install and uninstall tested in a clean directory.
- [ ] No user audio, local tools or secrets included.
- [ ] License notices included inside both package formats.
- [ ] No `ffmpeg.exe` anywhere in the packaged tree (GPL corresponding source stays out of scope).
- [ ] Release checksums and source archive published.
