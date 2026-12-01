"""Download the published Release assets and run the shipped build as a new user would.

This checks the artifact GitHub produced, not the one on this machine: the checksums
must match what is served, the portable archive must contain no FFmpeg, it must refuse
to self-test without an engine, and it must convert once ffmpeg.exe is placed beside it.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
API = "https://api.github.com/repos/Buggist/yinjie"
ENGINE = ROOT / "tools" / "ffmpeg.exe"
VERIFY = ROOT / "tools" / "verify_delivery.py"
EXPECTED = {"yinjie-1.1.0-setup.exe", "yinjie-1.1.0-portable.zip",
            "yinjie-1.1.0-source.zip", "SHA256SUMS.txt"}


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "yinjie-release-check"})
    with urllib.request.urlopen(request, timeout=600) as response:
        return response.read()


def verify_delivery(exe: Path) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(VERIFY), str(exe)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=420,
    )
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def check_checksums(assets: list[dict]) -> dict[str, bytes]:
    listed = {}
    for line in get(next(a["browser_download_url"] for a in assets if a["name"] == "SHA256SUMS.txt")
                    ).decode("utf-8-sig").splitlines():
        if line.strip():
            digest, name = line.split()
            listed[name.strip()] = digest.strip().lower()
    if set(listed) != {name for name in EXPECTED if name != "SHA256SUMS.txt"}:
        raise SystemExit(f"SHA256SUMS.txt lists {sorted(listed)}")
    payloads = {}
    for asset in assets:
        if asset["name"] == "SHA256SUMS.txt":
            continue
        data = get(asset["browser_download_url"])
        digest = hashlib.sha256(data).hexdigest()
        if digest != listed[asset["name"]]:
            raise SystemExit(f"checksum mismatch for {asset['name']}")
        print(f"sha256 ok {asset['name']} {len(data) / 1048576:.2f} MB")
        payloads[asset["name"]] = data
    return payloads


def main() -> int:
    release = json.loads(get(f"{API}/releases/latest").decode("utf-8"))
    assets = release["assets"]
    print(f"release {release['tag_name']} draft={release['draft']} prerelease={release['prerelease']} "
          f"assets={len(assets)} published={release['published_at']}")
    names = {asset["name"] for asset in assets}
    if EXPECTED - names:
        raise SystemExit(f"Release is missing assets: {sorted(EXPECTED - names)}")
    for asset in assets:
        print(f"  {asset['name']} {asset['size'] / 1048576:.2f} MB state={asset['state']}")

    if not ENGINE.is_file():
        raise SystemExit("tools/ffmpeg.exe is needed for the positive check; run prepare_ffmpeg.ps1")
    payloads = check_checksums(assets)

    archive = zipfile.ZipFile(io.BytesIO(payloads["yinjie-1.1.0-portable.zip"]))
    leaked = [name for name in archive.namelist() if name.lower().endswith("ffmpeg.exe")]
    print(f"portable entries {len(archive.namelist())}, ffmpeg inside: {leaked or 'NONE (expected)'}")
    if leaked:
        raise SystemExit("FAIL: the published archive still bundles FFmpeg")

    with tempfile.TemporaryDirectory(prefix="yinjie-published-") as temporary:
        root = Path(temporary)
        archive.extractall(root)
        exe = next(root.rglob("音阶.exe"))
        code, output = verify_delivery(exe)
        print(f"--- published build without FFmpeg: exit {code}")
        print(output.strip()[-700:])
        if code == 0 or "rubberband" not in output:
            raise SystemExit("FAIL: expected a clear engine-missing failure")

        shutil.copy2(ENGINE, exe.parent / "ffmpeg.exe")
        code, output = verify_delivery(exe)
        print(f"--- published build with FFmpeg beside it: exit {code}")
        print(output.strip()[-400:])
        if code != 0 or "SELF_TEST_OK" not in output:
            raise SystemExit("FAIL: the published build did not convert")

    print("\nRESULT: published assets match their checksums, carry no FFmpeg, and convert "
          "once an engine is supplied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
