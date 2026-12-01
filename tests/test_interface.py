from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from main import DropArea, MainWindow


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="yinjie-ui-")
        self.directory = Path(self.temp.name)
        self.window = MainWindow()
        self.window.settings = _MemorySettings()
        # Unit tests must never block on modal dialogs; inspect window state instead.
        patcher = patch("main.QMessageBox.information", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def make_audio(self, name: str) -> Path:
        path = self.directory / name
        result = subprocess_run(
            [str(ROOT / "tools" / "ffmpeg.exe"), "-v", "error", "-y", "-f", "lavfi",
             "-i", "sine=frequency=440:duration=0.25", "-c:a",
             "libmp3lame" if path.suffix == ".mp3" else "pcm_s16le", str(path)]
        )
        if result:
            raise RuntimeError(result)
        return path

    def test_pitch_controls_are_clamped(self) -> None:
        self.window.set_semitones(12)
        self.assertEqual(self.window.semitones, 12)
        self.assertFalse(self.window.plus_button.isEnabled())
        self.window.set_semitones(-12)
        self.assertEqual(self.window.semitones, -12)
        self.assertFalse(self.window.minus_button.isEnabled())
        self.window.set_semitones(99)
        self.assertEqual(self.window.semitones, 12)
        self.window.set_semitones(-99)
        self.assertEqual(self.window.semitones, -12)
        self.assertEqual(self.window.slider.singleStep(), 1)

    def test_missing_engine_prompts_for_ffmpeg_instead_of_failing(self) -> None:
        source = self.make_audio("one.wav")
        with patch("main.find_engine", return_value=None), \
                patch("main.QMessageBox.warning", return_value=None) as warning:
            self.assertIsNone(self.window.refresh_engine(None))
            self.assertIn("未找到处理引擎", self.window.engine_button.text())
            self.assertEqual(self.window.engine_button.property("missing"), True)
            self.window.add_paths([str(source)])
        self.assertTrue(warning.called)
        self.assertEqual(self.window.table.rowCount(), 0)

    def test_drop_accepts_multiple_files(self) -> None:
        one = self.make_audio("one.wav")
        two = self.make_audio("two.mp3")
        self.send_drop([one, two])
        self.assertEqual(self.window.table.rowCount(), 2)
        self.send_drop([one])
        self.assertEqual(self.window.table.rowCount(), 2)

    def test_drop_expands_folder_recursively(self) -> None:
        folder = self.directory / "folder"
        nested = folder / "nested"
        nested.mkdir(parents=True)
        self.make_audio("unused.wav")
        import shutil
        source = self.directory / "unused.wav"
        shutil.copy2(source, folder / "root.wav")
        shutil.copy2(source, nested / "child.wav")
        (nested / "skip.txt").write_text("x", encoding="utf-8")
        self.send_drop([folder])
        self.assertEqual(self.window.table.rowCount(), 2)

    def test_slider_refreshes_every_queue_row(self) -> None:
        self.make_audio("one.wav")
        self.window.add_paths([str(self.directory / "one.wav")])
        self.window.set_semitones(7)
        self.assertEqual(self.window.table.item(0, 1).text(), "+7")
        self.window.set_semitones(-5)
        self.assertEqual(self.window.table.item(0, 1).text(), "-5")

    def test_worker_converts_without_blocking_gui(self) -> None:
        from PySide6.QtCore import QEventLoop, QTimer
        source = self.make_audio("worker.wav")
        self.window.output_edit.setText(str(self.directory / "output"))
        (self.directory / "output").mkdir()
        self.window.custom_output_radio.setChecked(True)
        self.window.add_paths([str(source)])
        self.window.set_semitones(3)
        self.window.start_conversion()
        self.assertTrue(self.window.running)
        loop = QEventLoop()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        self.window.worker.finished.connect(loop.quit)
        timeout.start(15000)
        loop.exec()
        timeout.stop()
        self.assertFalse(self.window.running)
        self.assertEqual(self.items_status(self.window, 0), "done")
        self.assertTrue(self.window.items[0].output.is_file())
        QTest.qWait(100)

    @staticmethod
    def items_status(window, row):
        return window.items[row].status

    def send_drop(self, paths: list[Path]) -> None:
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
        area = self.window.findChild(DropArea)
        enter = QDragEnterEvent(QPoint(20, 20), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.app.sendEvent(area, enter)
        self.assertTrue(enter.isAccepted())
        drop = QDropEvent(QPointF(20, 20), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.app.sendEvent(area, drop)
        self.assertTrue(drop.isAccepted())
        self.app.processEvents()


def subprocess_run(command: list[str]) -> str:
    import subprocess
    process = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return "" if process.returncode == 0 else process.stderr


class _MemorySettings:
    def __init__(self):
        self.values = {}

    def value(self, key, default=None, type=None):
        return self.values.get(key, default)

    def setValue(self, key, value):
        self.values[key] = value

    def sync(self):
        pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
