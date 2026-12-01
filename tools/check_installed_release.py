"""Install the release setup silently, then prove the engine behaviour of the installed app."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.1.0"
SETUP = ROOT / "dist" / f"音阶-{VERSION}-安装版.exe"
TARGET = Path(tempfile.gettempdir()) / f"yinjie-{VERSION}-test"
ENGINE = ROOT / "tools" / "ffmpeg.exe"
VERIFY = ROOT / "tools" / "verify_delivery.py"


def run(command: list[str], label: str) -> subprocess.CompletedProcess:
    print(f"\n### {label}")
    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=600)
    print((result.stdout or "").strip()[-1500:])
    if result.stderr.strip():
        print("STDERR:", result.stderr.strip()[-800:])
    print(f"exit={result.returncode}")
    return result


def main() -> int:
    if SETUP.stat().st_mtime < time.time() - 3600:
        raise SystemExit("The installer is older than an hour; rebuild first.")
    if TARGET.exists():
        raise SystemExit(f"Refusing to reuse {TARGET}; remove it manually.")
    exe = TARGET / "音阶.exe"
    try:
        run([str(SETUP), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
             f"/DIR={TARGET}", "/CURRENTUSER"], "silent install")
        if not exe.is_file():
            raise SystemExit("install produced no executable")
        shipped = sorted(p.name for p in TARGET.rglob("ffmpeg.exe"))
        print(f"installed ffmpeg.exe files: {shipped or 'NONE (expected)'}")
        print(f"installed top level: {sorted(p.name for p in TARGET.iterdir())}")

        missing = run([sys.executable, "-X", "utf8", str(VERIFY), str(exe)],
                      "self-test with no FFmpeg installed")
        if missing.returncode == 0:
            raise SystemExit("FAIL: the app claimed success without an engine")

        shutil.copy2(ENGINE, exe.parent / "ffmpeg.exe")
        found = run([sys.executable, "-X", "utf8", str(VERIFY), str(exe)],
                    "self-test with ffmpeg.exe placed next to the app")
        if found.returncode != 0:
            raise SystemExit("FAIL: dropping ffmpeg.exe next to the app did not work")
        print("\nRESULT: installed app fails without FFmpeg and works once it is placed beside it.")
        return 0
    finally:
        uninstall = TARGET / "unins000.exe"
        if uninstall.is_file():
            run([str(uninstall), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], "silent uninstall")
        time.sleep(2)
        if TARGET.exists():
            shutil.rmtree(TARGET, ignore_errors=True)
        print("cleanup:", "removed" if not TARGET.exists() else f"left at {TARGET}")


if __name__ == "__main__":
    raise SystemExit(main())
