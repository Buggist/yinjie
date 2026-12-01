"""Render the interface and save README's screenshot.

Demo audio is generated locally with FFmpeg; nothing is uploaded and no mock widgets
are drawn — the PNG is a pixel grab of the running window.

Default mode is headless (QT_QPA_PLATFORM=offscreen) and needs the Windows font files
registered by hand, because Qt's offscreen platform finds no system fonts. That mode
substitutes a fallback font whose metrics differ from the real one, so table cells and
button captions render wrong. Use --live to draw with the normal Windows platform.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

LIVE = "--live" in sys.argv
if not LIVE:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from audio_engine import find_engine
from main import MainWindow

DEMO = [
    ("示例音乐.mp3", "libmp3lame", 258),
    ("示例录音.wav", "pcm_s16le", 314),
]
FONTS = ["msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "segoeuib.ttf"]


def load_fonts() -> None:
    missing = []
    for name in FONTS:
        path = Path("C:/Windows/Fonts") / name
        if path.is_file():
            QFontDatabase.addApplicationFont(str(path))
        else:
            missing.append(name)
    families = set(QFontDatabase.families())
    if "Microsoft YaHei UI" not in families:
        raise SystemExit(f"No usable CJK font was registered (missing: {missing}); aborting.")
    if missing:
        print(f"note: optional fonts absent: {missing}")


def make_demo_audio(engine: Path, directory: Path) -> list[str]:
    paths = []
    for name, codec, seconds in DEMO:
        target = directory / name
        subprocess.run(
            [str(engine), "-v", "error", "-y", "-f", "lavfi",
             "-i", f"sine=frequency=220:duration={seconds}",
             "-c:a", codec, str(target)],
            check=True, capture_output=True,
        )
        paths.append(str(target))
    return paths


def main() -> int:
    engine = find_engine()
    if engine is None:
        raise SystemExit("Run tools/prepare_ffmpeg.ps1 first: the demo audio needs FFmpeg.")
    with tempfile.TemporaryDirectory(prefix="yinjie-shot-") as temporary:
        settings_root = Path(temporary) / "settings"
        settings_root.mkdir()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(settings_root))
        app = QApplication.instance() or QApplication([])
        if not LIVE:
            load_fonts()
        app.setApplicationName("音阶")
        app.setOrganizationName("Yinjie-screenshot")
        app.setStyle("Fusion")
        window = MainWindow()
        window.add_paths(make_demo_audio(engine.path, Path(temporary)))
        window.set_semitones(-2)
        window.show()
        for _ in range(5):
            app.processEvents()
        output = ROOT / "docs" / "images" / "ui.png"
        output.parent.mkdir(parents=True, exist_ok=True)
        QTest.qWait(700)
        if LIVE:
            # QWidget::grab() repaints from the widget tree and can differ from what is on
            # screen (clipped captions, missing cell text). Capture the real pixels instead.
            window.raise_()
            window.activateWindow()
            QTest.qWait(400)
            pixmap = window.screen().grabWindow(int(window.winId()))
        else:
            pixmap = window.grab()
        if pixmap.isNull() or pixmap.width() < 800:
            raise SystemExit(f"Grabbed a broken image: {pixmap.width()}x{pixmap.height()}")
        pixmap.save(str(output))
        print(f"SAVED {output} platform={'windows' if LIVE else 'offscreen'} "
              f"{pixmap.width()}x{pixmap.height()} engine={engine.version} "
              f"rows={window.table.rowCount()} bytes={output.stat().st_size}")
        window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
