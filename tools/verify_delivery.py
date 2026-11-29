from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path


def verify(executable: Path) -> None:
    executable = executable.resolve()
    if not executable.is_file():
        raise SystemExit(f"Missing executable: {executable}")
    # Deliberately omit PATH, PYTHONPATH and other development-environment variables.
    environment = {
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "windir": os.environ.get("windir", os.environ.get("SystemRoot", r"C:\Windows")),
        "TEMP": os.environ.get("TEMP", str(Path.home())),
        "TMP": os.environ.get("TMP", str(Path.home())),
        "USERPROFILE": os.environ.get("USERPROFILE", str(Path.home())),
        "APPDATA": os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")),
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")),
        "COMSPEC": os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe"),
        "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD"),
        "QT_QPA_PLATFORM": "offscreen",
    }
    print(f"VERIFY_START {executable}", flush=True)
    process = subprocess.run(
        [str(executable), "--self-test"], env=environment,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    print(process.stdout.strip())
    if process.stderr.strip():
        print(process.stderr.strip(), file=sys.stderr)
    if process.returncode != 0 or "SELF_TEST_OK" not in process.stdout:
        raise SystemExit(f"Delivery self-test failed with exit code {process.returncode}")
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    print(f"SHA256 {digest}")
    print(f"SIZE {executable.stat().st_size}")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
