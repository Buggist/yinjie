from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QFileDialog, QFrame,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QRadioButton,
    QSlider, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from audio_engine import (
    APP_NAME, ENGINE_REQUIRED_HINT, INPUT_FILTER, AudioInfo, ConversionSettings,
    EngineInfo, collect_audio_paths, engine_info, file_size_text, find_engine,
    format_duration, probe_audio, require_engine, run_conversion, semitone_label,
)

VERSION = "1.1.0"


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / name


@dataclass
class QueueItem:
    info: AudioInfo
    status: str = "queued"
    progress: float = 0.0
    message: str = ""
    output: Path | None = None


class ConversionWorker(QObject):
    started = Signal(int, int)
    progress = Signal(int, float, float)
    completed = Signal(int, object)
    failed = Signal(int, str)
    finished = Signal(int, int)

    def __init__(self, jobs: list[tuple[int, QueueItem, ConversionSettings]]):
        super().__init__()
        self.jobs = jobs
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True

    def run(self) -> None:
        successes = 0
        failures = 0
        self.started.emit(0, len(self.jobs))
        for index, (row, item, settings) in enumerate(self.jobs):
            if self.stopped:
                break
            self.started.emit(index, len(self.jobs))

            started_at = time.monotonic()

            def check_stop() -> bool:
                return self.stopped

            def update(value: float) -> None:
                self.progress.emit(row, value, time.monotonic() - started_at)

            try:
                result = run_conversion(item.info, settings, check_stop, update)
                successes += 1
                self.completed.emit(row, result)
            except InterruptedError:
                break
            except Exception as exc:
                failures += 1
                self.failed.emit(row, str(exc))
        self.finished.emit(successes, failures)


class DropArea(QFrame):
    filesDropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setMinimumHeight(162)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(5)
        icon = QLabel()
        icon.setPixmap(QIcon(str(resource_path("add_folder.svg"))).pixmap(30, 30))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("把音乐拖到这里")
        title.setObjectName("dropTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail = QLabel("支持多个文件、整个文件夹 · 自动递归扫描")
        detail.setObjectName("dropDetail")
        detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        formats = QLabel("WAV  MP3  FLAC  M4A  AAC  OGG  OPUS  WMA  AIFF")
        formats.setObjectName("dropFormats")
        formats.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for widget in (icon, title, detail, formats):
            layout.addWidget(widget)
        layout.addStretch()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragging", True)
            self.style().unpolish(self)
            self.style().polish(self)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragging", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragging", False)
        self.style().unpolish(self)
        self.style().polish(self)
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.filesDropped.emit(paths)
        else:
            event.ignore()


class IconButton(QPushButton):
    def __init__(self, icon_name: str, text: str = "", tooltip: str = ""):
        super().__init__(QIcon(str(resource_path(icon_name))), text)
        self.setToolTip(tooltip or text)
        self.setIconSize(QSize(18, 18))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — 音乐升降调")
        self.setWindowIcon(QIcon(str(resource_path("app.svg"))))
        self.resize(1120, 790)
        self.setMinimumSize(960, 690)
        self.setAcceptDrops(True)
        self.items: list[QueueItem] = []
        self.worker: ConversionWorker | None = None
        self.thread: QThread | None = None
        self.running = False
        self.settings = QSettings("Yinjie", "MusicPitchShifter")
        self.engine: EngineInfo | None = None
        self.saved_semitones = self.clamp_pitch(int(self.settings.value("semitones", 0)))
        self.setup_ui()
        self.set_semitones(self.saved_semitones)
        saved_output = self.settings.value("output_directory", "", str)
        if saved_output and Path(saved_output).is_dir():
            self.output_edit.setText(saved_output)
            self.custom_output_radio.setChecked(True)
        self.refresh_engine(self.settings.value("engine_path", "", str) or None)
        self.update_ui_state()
        self.statusBar().showMessage("就绪 · 音频在本机处理，不会上传")

    def refresh_engine(self, configured: str | None) -> EngineInfo | None:
        self.engine = find_engine(configured)
        if self.engine:
            self.engine_button.setText(f"处理引擎 FFmpeg {self.engine.version}")
            self.engine_button.setToolTip(
                f"{self.engine.path}\n\n把 ffmpeg.exe 放在音阶.exe 同一个文件夹，或点此选择它的位置。"
            )
        else:
            self.engine_button.setText("未找到处理引擎 · 点击设置")
            self.engine_button.setToolTip(ENGINE_REQUIRED_HINT)
        self.engine_button.setProperty("missing", self.engine is None)
        self.engine_button.style().unpolish(self.engine_button)
        self.engine_button.style().polish(self.engine_button)
        self.update_ui_state()
        return self.engine

    def ensure_engine(self) -> Path | None:
        """Return a usable FFmpeg, prompting for its location when none was found."""
        if self.engine:
            return self.engine.path
        info = self.refresh_engine(self.settings.value("engine_path", "", str) or None)
        if info:
            return info.path
        answer = QMessageBox.warning(
            self, "缺少音频处理引擎",
            f"{ENGINE_REQUIRED_HINT}\n\n现在就选择一个 ffmpeg.exe 吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.choose_engine()
        return self.engine.path if self.engine else None

    def choose_engine(self) -> None:
        start = str(self.engine.path.parent) if self.engine else str(Path.home())
        chosen, _ = QFileDialog.getOpenFileName(
            self, "选择 ffmpeg.exe", start, "FFmpeg (ffmpeg.exe FFmpeg.EXE);;所有文件 (*.*)"
        )
        if not chosen:
            return
        info = engine_info(Path(chosen).resolve())
        if not info.usable:
            QMessageBox.warning(self, "这个 FFmpeg 不能用", f"{info.path}\n{info.detail}\n\n{ENGINE_REQUIRED_HINT}")
            return
        self.settings.setValue("engine_path", str(info.path))
        self.refresh_engine(str(info.path))
        self.statusBar().showMessage(f"{info.detail} · {info.path}", 8000)

    @staticmethod
    def clamp_pitch(value: int) -> int:
        return max(-12, min(12, value))

    def setup_ui(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #F6F7FB; color: #292735; font-family: 'Microsoft YaHei UI', 'Segoe UI'; font-size: 13px; }
            QWidget#topBar { background: white; border-bottom: 1px solid #E8E7EF; }
            QLabel#appName { font-size: 22px; font-weight: 700; color: #25222F; }
            QLabel#appSubtitle { color: #9692A5; font-size: 12px; }
            QLabel#localBadge { color: #4C8A70; background: #EEF7F2; border-radius: 11px; padding: 6px 11px; font-size: 11px; }
            QWidget#card, QFrame#card { background: white; border: 1px solid #E8E7EF; border-radius: 12px; }
            QLabel#sectionTitle { font-size: 15px; font-weight: 600; color: #35313F; }
            QLabel#muted { color: #9692A5; font-size: 12px; }
            QLabel#hint { color: #9692A5; font-size: 11px; }
            QLabel#pitchValue { font-size: 35px; font-weight: 700; color: #6C5CE7; }
            QLabel#pitchName { color: #6C5CE7; font-size: 13px; font-weight: 600; }
            QPushButton { border: 1px solid #DEDCE7; border-radius: 7px; background: white; color: #514C60; padding: 8px 14px; font-weight: 500; }
            QPushButton:hover { background: #F4F2FC; border-color: #C7C0F2; color: #5948D6; }
            QPushButton:pressed { background: #EAE6FA; }
            QPushButton:disabled { color: #B9B5C5; background: #F6F5F9; border-color: #ECEAF1; }
            QPushButton#primary { background: #6C5CE7; border: none; color: white; font-size: 15px; font-weight: 600; padding: 13px; border-radius: 9px; }
            QPushButton#primary:hover { background: #5D4CD8; }
            QPushButton#primary:pressed { background: #5141C8; }
            QPushButton#primary:disabled { background: #C9C3EF; color: #F6F4FF; }
            QPushButton#danger { color: #C94B5D; border-color: #E8C6CB; }
            QPushButton#danger:hover { background: #FDF0F2; border-color: #DFA1AB; color: #B63C4E; }
            QPushButton#step { font-size: 20px; padding: 5px; border-radius: 7px; }
            QPushButton#engineBadge { color: #4C8A70; background: #EEF7F2; border: none; border-radius: 11px; padding: 6px 11px; font-size: 11px; }
            QPushButton#engineBadge:hover { background: #E2F0E8; }
            QPushButton#engineBadge[missing="true"] { color: #B63C4E; background: #FBEDEF; }
            QPushButton#engineBadge[missing="true"]:hover { background: #F6E2E5; }
            QFrame#dropArea { border: 2px dashed #D8D3F0; border-radius: 11px; background: #FAF9FE; }
            QFrame#dropArea:hover { border-color: #AFA4EF; background: #F7F5FF; }
            QFrame#dropArea[property="dragging"="true"] { border-color: #6C5CE7; background: #EEEAFE; }
            QLabel#dropTitle { font-size: 16px; font-weight: 600; color: #5A526C; }
            QLabel#dropDetail { color: #9892AA; font-size: 12px; }
            QLabel#dropFormats { color: #AAA5B9; font-size: 10px; }
            QSlider::groove:horizontal { height: 6px; border-radius: 3px; background: #E9E6F3; }
            QSlider::sub-page:horizontal { background: #B9AEF3; border-radius: 3px; }
            QSlider::handle:horizontal { width: 20px; height: 20px; margin: -7px 0; border-radius: 10px; background: #6C5CE7; border: 3px solid white; box-shadow: 0 0 0 1px #6C5CE7; }
            QLineEdit { border: 1px solid #DEDCE7; border-radius: 6px; padding: 7px 9px; background: white; color: #514C60; }
            QLineEdit:focus { border-color: #9D8FEA; }
            QRadioButton, QCheckBox { spacing: 6px; color: #5A5567; }
            QTableWidget { border: none; background: white; alternate-background-color: #FCFBFE; gridline-color: #EFEDF4; selection-background-color: #F0EDFC; selection-color: #393342; outline: none; }
            QTableWidget::item { padding: 7px 6px; border-bottom: 1px solid #F0EEF5; }
            QHeaderView::section { background: #FAF9FC; color: #9993A8; font-size: 11px; border: none; border-bottom: 1px solid #ECE9F2; padding: 10px 8px; font-weight: 500; }
            QProgressBar { border: none; border-radius: 3px; background: #EEEAF8; height: 7px; text-align: center; color: transparent; }
            QProgressBar::chunk { border-radius: 3px; background: #7765E9; }
            QStatusBar { color: #8D879E; background: #F6F7FB; border-top: 1px solid #E8E7EF; font-size: 11px; }
            QToolTip { background: #34303F; color: white; border: none; padding: 6px 8px; }
        """)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        top = QWidget()
        top.setObjectName("topBar")
        top.setFixedHeight(84)
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(28, 14, 28, 14)
        logo = QLabel()
        logo.setPixmap(QIcon(str(resource_path("app.svg"))).pixmap(46, 46))
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(QLabel(APP_NAME, objectName="appName"))
        names.addWidget(QLabel("音乐升降调 · 保持原有节奏", objectName="appSubtitle"))
        top_layout.addWidget(logo)
        top_layout.addLayout(names)
        top_layout.addStretch()
        top_layout.addWidget(QLabel("本地处理 · 无需联网", objectName="localBadge"))
        self.engine_button = QPushButton(objectName="engineBadge")
        self.engine_button.clicked.connect(self.choose_engine)
        top_layout.addWidget(self.engine_button)
        root.addWidget(top)

        content = QHBoxLayout()
        content.setContentsMargins(24, 22, 24, 20)
        content.setSpacing(18)
        left = QVBoxLayout()
        left.setSpacing(14)
        drop = DropArea()
        drop.filesDropped.connect(self.add_paths)
        left.addWidget(drop)

        queue_card = QWidget()
        queue_card.setObjectName("card")
        queue_layout = QVBoxLayout(queue_card)
        queue_layout.setContentsMargins(16, 14, 16, 14)
        queue_layout.setSpacing(10)
        queue_header = QHBoxLayout()
        title = QLabel("转换队列")
        title.setObjectName("sectionTitle")
        self.queue_count = QLabel("0 个文件", objectName="muted")
        queue_header.addWidget(title)
        queue_header.addWidget(self.queue_count)
        queue_header.addStretch()
        self.clear_done_button = IconButton("close.svg", "清除已完成", "只移除转换成功和失败的项目")
        self.clear_done_button.clicked.connect(self.clear_finished)
        queue_header.addWidget(self.clear_done_button)
        queue_layout.addLayout(queue_header)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["文件名", "音高", "时长 / 大小", "转换进度", "操作"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setColumnWidth(0, 295)
        self.table.setColumnWidth(1, 104)
        self.table.setColumnWidth(2, 112)
        self.table.setColumnWidth(3, 175)
        self.table.setColumnWidth(4, 52)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setMinimumHeight(270)
        queue_layout.addWidget(self.table, 1)
        self.empty_label = QLabel("队列还是空的，添加音乐后即可开始")
        self.empty_label.setObjectName("muted")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        queue_layout.addWidget(self.empty_label)
        left.addWidget(queue_card, 1)
        content.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(14)
        pitch_card = QWidget()
        pitch_card.setObjectName("card")
        pitch_layout = QVBoxLayout(pitch_card)
        pitch_layout.setContentsMargins(20, 18, 20, 18)
        pitch_layout.setSpacing(10)
        heading = QHBoxLayout()
        heading.addWidget(QLabel("升降调", objectName="sectionTitle"))
        heading.addStretch()
        heading.addWidget(QLabel("单位：半音", objectName="muted"))
        pitch_layout.addLayout(heading)
        value_row = QHBoxLayout()
        value_row.addStretch()
        self.pitch_value = QLabel("0", objectName="pitchValue")
        self.pitch_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value_row.addWidget(self.pitch_value)
        value_row.addStretch()
        pitch_layout.addLayout(value_row)
        self.pitch_name = QLabel("原调", objectName="pitchName")
        self.pitch_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pitch_layout.addWidget(self.pitch_name)
        slider_row = QHBoxLayout()
        self.minus_button = QPushButton("−", objectName="step")
        self.minus_button.setFixedSize(36, 34)
        self.minus_button.clicked.connect(lambda: self.set_semitones(self.semitones - 1))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(-12, 12)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(1)
        self.slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider.setTickInterval(3)
        self.slider.valueChanged.connect(self.set_semitones)
        self.plus_button = QPushButton("+", objectName="step")
        self.plus_button.setFixedSize(36, 34)
        self.plus_button.clicked.connect(lambda: self.set_semitones(self.semitones + 1))
        slider_row.addWidget(self.minus_button)
        slider_row.addWidget(self.slider, 1)
        slider_row.addWidget(self.plus_button)
        pitch_layout.addLayout(slider_row)
        limits = QHBoxLayout()
        limits.addWidget(QLabel("−12"))
        limits.addStretch()
        limits.addWidget(QLabel("0"))
        limits.addStretch()
        limits.addWidget(QLabel("+12"))
        pitch_layout.addLayout(limits)
        pitch_layout.addWidget(QLabel("只改变音高，速度固定为 1.0，不改变节奏。", objectName="hint"))
        right.addWidget(pitch_card)

        output_card = QWidget()
        output_card.setObjectName("card")
        output_layout = QVBoxLayout(output_card)
        output_layout.setContentsMargins(20, 18, 20, 18)
        output_layout.setSpacing(10)
        output_layout.addWidget(QLabel("输出位置", objectName="sectionTitle"))
        self.output_group = QButtonGroup(self)
        self.source_output_radio = QRadioButton("保存在原文件旁边")
        self.custom_output_radio = QRadioButton("保存到指定文件夹")
        self.output_group.addButton(self.source_output_radio)
        self.output_group.addButton(self.custom_output_radio)
        self.source_output_radio.setChecked(True)
        output_layout.addWidget(self.source_output_radio)
        output_layout.addWidget(self.custom_output_radio)
        path_row = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("选择输出文件夹…")
        self.output_edit.setReadOnly(True)
        self.browse_button = QPushButton("浏览…")
        self.browse_button.clicked.connect(self.browse_output)
        path_row.addWidget(self.output_edit, 1)
        path_row.addWidget(self.browse_button)
        output_layout.addLayout(path_row)
        self.overwrite_notice = QLabel("输出保持原格式；同名文件自动追加序号，不覆盖原文件。", objectName="hint")
        self.overwrite_notice.setWordWrap(True)
        output_layout.addWidget(self.overwrite_notice)
        right.addWidget(output_card)

        action_card = QWidget()
        action_card.setObjectName("card")
        action_layout = QVBoxLayout(action_card)
        action_layout.setContentsMargins(16, 16, 16, 16)
        action_layout.setSpacing(9)
        buttons = QHBoxLayout()
        self.add_files_button = IconButton("add_file.svg", "添加文件", "选择一个或多个音频文件")
        self.add_folder_button = IconButton("add_folder.svg", "添加文件夹", "递归添加文件夹内的音频")
        self.add_files_button.clicked.connect(self.choose_files)
        self.add_folder_button.clicked.connect(self.choose_folder)
        buttons.addWidget(self.add_files_button, 1)
        buttons.addWidget(self.add_folder_button, 1)
        action_layout.addLayout(buttons)
        self.start_button = QPushButton("开始转换", objectName="primary")
        self.start_button.clicked.connect(self.start_conversion)
        action_layout.addWidget(self.start_button)
        self.stop_button = QPushButton("停止转换", objectName="danger")
        self.stop_button.clicked.connect(self.stop_conversion)
        action_layout.addWidget(self.stop_button)
        self.open_output_button = QPushButton("打开输出文件夹")
        self.open_output_button.clicked.connect(self.open_last_output)
        action_layout.addWidget(self.open_output_button)
        self.summary_label = QLabel("等待添加音频", objectName="muted")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        action_layout.addWidget(self.summary_label)
        right.addWidget(action_card)
        right.addStretch()
        content.addLayout(right)
        root.addLayout(content, 1)
        self.setCentralWidget(central)

    @property
    def semitones(self) -> int:
        return self.slider.value()

    def set_semitones(self, value: int) -> None:
        if self.running:
            return
        value = self.clamp_pitch(value)
        self.slider.blockSignals(True)
        self.slider.setValue(value)
        self.slider.blockSignals(False)
        self.pitch_value.setText(f"{value:+d}" if value else "0")
        self.pitch_name.setText(semitone_label(value))
        self.settings.setValue("semitones", value)
        self.refresh_table()
        self.update_ui_state()

    def choose_files(self) -> None:
        if self.running:
            return
        files, _ = QFileDialog.getOpenFileNames(self, "选择音频文件", str(Path.home()), INPUT_FILTER)
        if files:
            self.add_paths(files)

    def choose_folder(self) -> None:
        if self.running:
            return
        folder = QFileDialog.getExistingDirectory(self, "选择音频文件夹", str(Path.home()))
        if folder:
            self.add_paths([folder])

    def browse_output(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "选择输出文件夹", self.output_edit.text() or str(Path.home())
        )
        if folder:
            self.output_edit.setText(folder)
            self.custom_output_radio.setChecked(True)
            self.settings.setValue("output_directory", folder)

    def add_paths(self, paths: list[str]) -> None:
        if self.running:
            QMessageBox.information(self, APP_NAME, "正在转换，请停止后再添加文件。")
            return
        files, unsupported = collect_audio_paths(paths)
        engine = None
        if files:
            engine = self.ensure_engine()
            if engine is None:
                return
        known = {os.path.normcase(str(item.info.path)) for item in self.items}
        added = 0
        duplicates = 0
        invalid = 0
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for path in files:
                key = os.path.normcase(str(path))
                if key in known:
                    duplicates += 1
                    continue
                try:
                    info = probe_audio(path, engine)
                except Exception:
                    invalid += 1
                    continue
                self.items.append(QueueItem(info))
                known.add(key)
                added += 1
        finally:
            QApplication.restoreOverrideCursor()
        if added:
            self.statusBar().showMessage(f"已添加 {added} 个音频", 5000)
        elif not unsupported and not duplicates and not invalid:
            self.statusBar().showMessage("没有找到可添加的音频", 5000)
        if duplicates or unsupported or invalid:
            parts = []
            if duplicates:
                parts.append(f"跳过 {duplicates} 个重复文件")
            if unsupported:
                parts.append(f"忽略 {unsupported} 个非音频文件")
            if invalid:
                parts.append(f"{invalid} 个文件无法读取")
            QMessageBox.information(self, "添加完成", "；".join(parts))
        self.refresh_table()
        self.update_ui_state()

    def refresh_table(self) -> None:
        table = self.table
        table.setUpdatesEnabled(False)
        table.setRowCount(len(self.items))
        status_names = {
            "queued": "等待转换", "running": "转换中", "done": "已完成", "error": "失败", "cancelled": "已停止"
        }
        for row, item in enumerate(self.items):
            info = item.info
            name = QTableWidgetItem(info.path.name)
            name.setToolTip(str(info.path))
            table.setItem(row, 0, name)
            pitch = QTableWidgetItem(f"{self.semitones:+d}" if self.semitones else "0")
            pitch.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 1, pitch)
            size = file_size_text(info.path.stat().st_size) if info.path.exists() else "不可用"
            detail = QTableWidgetItem(f"{format_duration(info.duration)} · {size}")
            detail.setToolTip(
                f"格式：{info.format_name}\n采样率：{info.sample_rate} Hz\n声道：{info.channels}\n路径：{info.path}"
            )
            table.setItem(row, 2, detail)
            progress = QProgressBar()
            progress.setRange(0, 100)
            progress.setValue(int(item.progress))
            progress.setTextVisible(False)
            progress.setToolTip(status_names[item.status])
            if item.status == "done":
                progress.setValue(100)
                progress.setToolTip(f"已完成：{item.output}")
            table.setCellWidget(row, 3, progress)
            remove = IconButton("close.svg", "", "从队列移除")
            remove.setFixedSize(29, 29)
            remove.setEnabled(not self.running and item.status != "running")
            remove.clicked.connect(lambda checked=False, target=row: self.remove_row(target))
            table.setCellWidget(row, 4, remove)
            color = {
                "done": QColor("#4C8A70"), "error": QColor("#C94B5D"),
                "running": QColor("#6C5CE7"), "cancelled": QColor("#A18A48")
            }.get(item.status)
            if color:
                name.setForeground(color)
            if item.message:
                name.setToolTip(f"{name.toolTip()}\n{item.message}")
            table.setRowHeight(row, 43)
        table.setUpdatesEnabled(True)
        self.empty_label.setVisible(not self.items)
        self.table.setVisible(bool(self.items))
        self.refresh_summary()

    def refresh_summary(self) -> None:
        pending = sum(item.status in {"queued", "running", "cancelled"} for item in self.items)
        done = sum(item.status == "done" for item in self.items)
        failed = sum(item.status == "error" for item in self.items)
        self.queue_count.setText(f"{len(self.items)} 个文件")
        if self.running:
            self.summary_label.setText(f"正在处理 · 剩余 {pending} 个")
        elif self.items:
            parts = []
            if done:
                parts.append(f"完成 {done}")
            if failed:
                parts.append(f"失败 {failed}")
            if pending:
                parts.append(f"待转换 {pending}")
            self.summary_label.setText(" · ".join(parts))
        else:
            self.summary_label.setText("等待添加音频")

    def update_ui_state(self) -> None:
        pending = any(item.status in {"queued", "cancelled"} for item in self.items)
        self.start_button.setEnabled(pending and not self.running and bool(self.items))
        self.start_button.setText("转换中…" if self.running else "开始转换")
        self.stop_button.setEnabled(self.running)
        self.stop_button.setVisible(self.running)
        self.slider.setEnabled(not self.running)
        self.minus_button.setEnabled(not self.running and self.semitones > -12)
        self.plus_button.setEnabled(not self.running and self.semitones < 12)
        self.add_files_button.setEnabled(not self.running)
        self.add_folder_button.setEnabled(not self.running)
        self.source_output_radio.setEnabled(not self.running)
        self.custom_output_radio.setEnabled(not self.running)
        self.browse_button.setEnabled(not self.running)
        self.clear_done_button.setEnabled(not self.running and any(i.status in {"done", "error"} for i in self.items))
        self.open_output_button.setEnabled(any(i.output and i.output.exists() for i in self.items))

    def remove_row(self, row: int) -> None:
        if self.running or not 0 <= row < len(self.items):
            return
        del self.items[row]
        self.refresh_table()
        self.update_ui_state()

    def clear_finished(self) -> None:
        if self.running:
            return
        self.items = [item for item in self.items if item.status not in {"done", "error"}]
        self.refresh_table()
        self.update_ui_state()

    def start_conversion(self) -> None:
        if self.running:
            return
        jobs: list[tuple[int, QueueItem, ConversionSettings]] = []
        output_directory = None
        if self.custom_output_radio.isChecked():
            output_directory = Path(self.output_edit.text()).expanduser() if self.output_edit.text() else None
            if output_directory is None or not output_directory.is_dir():
                QMessageBox.warning(self, "输出位置无效", "请选择一个已存在的输出文件夹。")
                self.custom_output_radio.setChecked(True)
                self.browse_output()
                return
        engine = self.ensure_engine()
        if engine is None:
            return
        settings = ConversionSettings(self.semitones, output_directory, engine)
        for row, item in enumerate(self.items):
            if item.status in {"queued", "cancelled"}:
                item.status = "queued"
                item.progress = 0.0
                item.message = ""
                jobs.append((row, item, settings))
        if not jobs:
            return
        self.running = True
        self.settings.setValue("output_directory", str(output_directory) if output_directory else "")
        self.worker = ConversionWorker(jobs)
        self.thread = QThread(self)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        # These slots touch widgets. Explicit queued delivery keeps every GUI operation
        # on the main thread even when PySide cannot infer a Python slot's receiver.
        self.worker.started.connect(self.job_started, Qt.ConnectionType.QueuedConnection)
        self.worker.progress.connect(self.job_progress, Qt.ConnectionType.QueuedConnection)
        self.worker.completed.connect(self.job_completed, Qt.ConnectionType.QueuedConnection)
        self.worker.failed.connect(self.job_failed, Qt.ConnectionType.QueuedConnection)
        self.worker.finished.connect(self.job_finished, Qt.ConnectionType.QueuedConnection)
        self.thread.finished.connect(self.cleanup_thread, Qt.ConnectionType.QueuedConnection)
        self.thread.start()
        self.refresh_table()
        self.update_ui_state()
        self.statusBar().showMessage("开始转换 · 可以最小化窗口，处理会继续")

    def job_started(self, index: int, total: int) -> None:
        if index >= total:
            return
        row = self.worker.jobs[index][0]
        item = self.items[row]
        item.status = "running"
        item.progress = 0.0
        self.refresh_summary()
        self.table.setItem(row, 0, QTableWidgetItem(item.info.path.name))
        self.statusBar().showMessage(f"正在转换 {index + 1}/{total}：{item.info.path.name}")

    def job_progress(self, row: int, value: float, elapsed: float) -> None:
        if row < len(self.items):
            self.items[row].progress = value
            widget = self.table.cellWidget(row, 3)
            if isinstance(widget, QProgressBar):
                widget.setValue(int(value))
                remaining = ""
                if elapsed > 0.5 and value >= 3:
                    eta = elapsed / value * (100 - value)
                    remaining = f" · 预计剩余 {format_duration(eta)}"
                widget.setToolTip(f"{value:.0f}%{remaining}")

    def job_completed(self, row: int, result) -> None:
        if row < len(self.items):
            item = self.items[row]
            item.status = "done"
            item.progress = 100.0
            item.output = result.output
            item.message = f"已保存：{result.output}"
            name = QTableWidgetItem(item.info.path.name)
            name.setForeground(QColor("#4C8A70"))
            name.setToolTip(item.message)
            self.table.setItem(row, 0, name)
            widget = self.table.cellWidget(row, 3)
            if isinstance(widget, QProgressBar):
                widget.setValue(100)
                widget.setToolTip(item.message)
        self.refresh_summary()
        self.update_ui_state()

    def job_failed(self, row: int, message: str) -> None:
        if row < len(self.items):
            item = self.items[row]
            item.status = "error"
            item.message = message
            name = QTableWidgetItem(item.info.path.name)
            name.setForeground(QColor("#C94B5D"))
            name.setToolTip(message)
            self.table.setItem(row, 0, name)
            widget = self.table.cellWidget(row, 3)
            if isinstance(widget, QProgressBar):
                widget.setToolTip(f"失败：{message}")
        self.refresh_summary()

    def job_finished(self, successes: int, failures: int) -> None:
        self.running = False
        for item in self.items:
            if item.status == "running":
                item.status = "cancelled"
        self.refresh_table()
        self.update_ui_state()
        if failures:
            self.statusBar().showMessage(f"转换结束：成功 {successes}，失败 {failures}（鼠标移到文件名查看原因）", 10000)
        else:
            self.statusBar().showMessage(f"转换完成：{successes} 个文件", 10000)
        if failures:
            QMessageBox.warning(self, "部分转换失败", f"成功 {successes} 个，失败 {failures} 个。\n将鼠标停在失败文件名上可查看具体原因。")

    def cleanup_thread(self) -> None:
        if self.worker:
            self.worker.deleteLater()
            self.worker = None
        if self.thread:
            self.thread.deleteLater()
            self.thread = None

    def stop_conversion(self) -> None:
        if self.worker:
            self.worker.stop()
            self.statusBar().showMessage("正在停止当前文件…")

    def open_last_output(self) -> None:
        outputs = [item.output for item in self.items if item.output and item.output.exists()]
        if not outputs:
            return
        folder = outputs[-1].parent
        os.startfile(str(folder))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        # The DropArea normally handles the gesture. This also makes queue/card gaps droppable.
        if event.mimeData().hasUrls() and not self.running:
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        if self.running:
            event.ignore()
            return
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.add_paths(paths)

    def closeEvent(self, event) -> None:
        if self.running:
            answer = QMessageBox.question(
                self, "退出确认", "转换仍在进行。退出会停止当前转换，确定退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.worker.stop()
            self.thread.quit()
            self.thread.wait(5000)
        if self.thread and self.thread.isRunning():
            if self.worker:
                self.worker.stop()
            self.thread.quit()
            self.thread.wait(5000)
        self.settings.sync()
        event.accept()


def self_test() -> int:
    """Offline delivery check used to verify the frozen executable on a clean install."""
    import array
    import math
    import tempfile
    import wave
    from audio_engine import ConversionSettings, EngineError, probe_audio, run_conversion

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    # Resolve the engine before any widget can open a modal dialog: a headless self-test
    # has nobody to click "OK", so a missing FFmpeg must exit fast with its reason.
    print("SELF_TEST_STAGE: engine", flush=True)
    try:
        engine = require_engine().path
    except EngineError as exc:
        print(f"SELF_TEST_FAIL: engine\n{exc}", flush=True)
        return 1

    with tempfile.TemporaryDirectory(prefix="yinjie-delivery-") as temporary:
        print("SELF_TEST_STAGE: python", flush=True)
        root = Path(temporary)
        source = root / "tone.wav"
        rate = 44100
        samples = array.array("h", (
            int(12000 * math.sin(2 * math.pi * 440 * index / rate))
            for index in range(rate)
        ))
        with wave.open(str(source), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(rate)
            audio.writeframes(samples.tobytes())
        app = QApplication.instance() or QApplication([])
        print("SELF_TEST_STAGE: qt", flush=True)
        app.setOrganizationName("Yinjie-delivery-test")
        app.setApplicationName(APP_NAME)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(root))
        window = MainWindow()
        print("SELF_TEST_STAGE: ui", flush=True)
        window.add_paths([str(source)])
        if window.table.rowCount() != 1:
            print("SELF_TEST_FAIL: queue", flush=True)
            return 1
        print("SELF_TEST_STAGE: probe", flush=True)
        info = probe_audio(source, engine)
        print("SELF_TEST_STAGE: convert", flush=True)
        result = run_conversion(
            info, ConversionSettings(12, root / "output", engine)
        )
        if not result.output.is_file() or abs(result.duration - 1.0) > 0.001:
            print("SELF_TEST_FAIL: conversion", flush=True)
            return 1
        window.close()
        print(f"SELF_TEST_OK: {result.output.name}", flush=True)
    return 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName("Yinjie")
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
