from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import threading
import time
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
        "PYTHONIOENCODING": "utf-8",
        "QT_QPA_PLATFORM": "offscreen",
    }
    print(f"VERIFY_START {executable}", flush=True)
    process = subprocess.Popen(
        [str(executable), "--self-test"], env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace",
    )
    assert process.stdout is not None and process.stderr is not None
    stdout_lines: list[str] = []

    def pump(stream, echo_stderr: bool = False) -> None:
        for line in stream:
            stdout_lines.append(line)
            print(line, end="", file=sys.stderr if echo_stderr else sys.stdout, flush=True)

    out_thread = threading.Thread(target=pump, args=(process.stdout,), daemon=True)
    err_thread = threading.Thread(target=pump, args=(process.stderr, True), daemon=True)
    out_thread.start()
    err_thread.start()
    deadline = time.monotonic() + 300
    while process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.25)
    if process.poll() is None:
        process.kill()
        process.wait(timeout=10)
        raise SystemExit("Delivery self-test timed out after 300 seconds")
    out_thread.join(timeout=5)
    err_thread.join(timeout=5)
    output = "".join(stdout_lines)
    if process.returncode != 0 or "SELF_TEST_OK" not in output:
        raise SystemExit(f"Delivery self-test failed with exit code {process.returncode}")
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    print(f"SHA256 {digest}")
    print(f"SIZE {executable.stat().st_size}")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
