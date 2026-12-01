from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


APP_NAME = "音阶"
SUPPORTED_EXTENSIONS = {
    ".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aiff", ".aif"
}
INPUT_FILTER = "音频文件 (*.wav *.mp3 *.flac *.m4a *.aac *.ogg *.opus *.wma *.aiff *.aif);;所有文件 (*.*)"

# The app ships no engine: FFmpeg is GPLv3 and would require us to publish its complete
# corresponding source. rubberband is not in every FFmpeg build, so a found binary is
# only accepted after the filter is confirmed present.
ENGINE_ENV_VAR = "YINJIE_FFMPEG"
PITCH_FILTER = "rubberband"
ENGINE_DOWNLOAD_PAGE = "https://www.gyan.dev/ffmpeg/builds/"
ENGINE_REQUIRED_HINT = (
    "音阶需要带 rubberband 滤镜的 FFmpeg，不是每个构建都编入了它。\n"
    f"推荐 {ENGINE_DOWNLOAD_PAGE} 的 ffmpeg-release-essentials.zip，本项目按该构建验证过。\n"
    "解压后把 bin\\ffmpeg.exe 放到音阶.exe 同一个文件夹，"
    "或点击音阶右上角的“处理引擎”按钮选择它的位置。"
)


class EngineError(ValueError):
    """No usable FFmpeg executable was found, or the found one lacks pitch shifting."""

    def __init__(self, message: str, guidance: str):
        super().__init__(f"{message}\n{guidance}")
        self.message = message
        self.guidance = guidance


@dataclass(frozen=True)
class AudioInfo:
    path: Path
    duration: float
    sample_rate: int
    channels: int
    format_name: str


@dataclass(frozen=True)
class EngineInfo:
    path: Path
    version: str
    usable: bool
    detail: str


@dataclass(frozen=True)
class ConversionSettings:
    semitones: int
    output_directory: Path | None  # None means next to each source file.
    engine: Path


@dataclass(frozen=True)
class ConversionResult:
    source: Path
    output: Path
    duration: float
    semitones: int


def pitch_ratio(semitones: int) -> float:
    if not isinstance(semitones, int) or not -12 <= semitones <= 12:
        raise ValueError("半音数必须是 -12 到 +12 之间的整数")
    return 2.0 ** (semitones / 12.0)


def semitone_label(semitones: int) -> str:
    if semitones > 0:
        return f"升 {semitones} 半音"
    if semitones < 0:
        return f"降 {abs(semitones)} 半音"
    return "原调"


def output_suffix(semitones: int) -> str:
    if semitones > 0:
        return f"_升{semitones}半音"
    if semitones < 0:
        return f"_降{abs(semitones)}半音"
    return "_已转换"


def format_duration(seconds: float | None) -> str:
    if seconds is None or not math.isfinite(seconds) or seconds < 0:
        return "--:--"
    total = int(round(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def file_size_text(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def app_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def engine_name() -> str:
    return "ffmpeg.exe" if os.name == "nt" else "ffmpeg"


def engine_candidates(configured: str | Path | None = None) -> list[Path]:
    """Candidate FFmpeg locations, most specific first."""
    found: dict[str, Path] = {}

    def add(path: str | Path | None) -> None:
        if not path:
            return
        try:
            candidate = Path(path).expanduser()
        except (OSError, ValueError):
            return
        if candidate.name:
            found.setdefault(os.path.normcase(str(candidate)), candidate)

    add(configured)
    add(os.environ.get(ENGINE_ENV_VAR))
    base = app_directory()
    add(base / engine_name())
    add(base / "tools" / engine_name())
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        add(Path(meipass) / "tools" / engine_name())
    add(shutil.which("ffmpeg"))
    return list(found.values())


def _has_pitch_filter(path: Path) -> bool:
    try:
        run = subprocess.run(
            [str(path), "-hide_banner", "-filters"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return False
    for line in run.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] == PITCH_FILTER and "->" in parts[2]:
            return True
    return False


def _probe_engine(path: Path) -> EngineInfo:
    try:
        run = subprocess.run(
            [str(path), "-hide_banner", "-version"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return EngineInfo(path, "", False, f"无法运行该程序（{exc.__class__.__name__}）")
    lines = (run.stdout or "").splitlines()
    if run.returncode != 0 or not lines:
        return EngineInfo(path, "", False, "这个文件不是可正常启动的 FFmpeg")
    match = re.match(r"ffmpeg version\s+([0-9][0-9.]*)", lines[0])
    version = match.group(1) if match else " ".join(lines[0].split()[:3])[:40] or "未知"
    if not _has_pitch_filter(path):
        return EngineInfo(path, version, False, f"这个 FFmpeg 编译时没有带上 {PITCH_FILTER} 滤镜")
    return EngineInfo(path, version, True, f"FFmpeg {version}，支持 {PITCH_FILTER} 升降调")


_capability_cache: dict[tuple[str, int, int], EngineInfo] = {}


def engine_info(path: str | Path) -> EngineInfo:
    """Describe one FFmpeg executable. Results are cached per file version."""
    candidate = Path(path)
    try:
        stat = candidate.stat()
    except OSError:
        return EngineInfo(candidate, "", False, "文件不存在")
    key = (os.path.normcase(str(candidate.resolve())), stat.st_mtime_ns, stat.st_size)
    cached = _capability_cache.get(key)
    if cached is not None:
        return cached
    info = _probe_engine(candidate)
    _capability_cache[key] = info
    return info


def find_engine(configured: str | Path | None = None) -> EngineInfo | None:
    """First usable FFmpeg in the search order, or None when there is none."""
    for candidate in engine_candidates(configured):
        if not candidate.is_file():
            continue
        info = engine_info(candidate)
        if info.usable:
            return info
    return None


def engine_error(configured: str | Path | None = None) -> EngineError:
    rejected = []
    searched = engine_candidates(configured)
    for candidate in searched:
        if candidate.is_file():
            info = engine_info(candidate)
            if not info.usable:
                rejected.append(f"{candidate}：{info.detail}")
    if rejected:
        message = "找到的 FFmpeg 不能用于升降调。\n" + "\n".join(rejected)
    else:
        message = "没有在本机找到 FFmpeg。\n已查找：\n" + "\n".join(str(path) for path in searched)
    return EngineError(message, ENGINE_REQUIRED_HINT)


def require_engine(configured: str | Path | None = None) -> EngineInfo:
    info = find_engine(configured)
    if info is None:
        raise engine_error(configured)
    return info


def decoded_duration(path: Path, engine: Path) -> float:
    """Get actual decoded duration for raw AAC, whose container header is only estimated."""
    process = subprocess.Popen(
        [str(engine), "-v", "error", "-i", str(path), "-map", "0:a:0",
         "-f", "null", "-progress", "pipe:1", "-"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    duration = 0.0
    assert process.stdout is not None
    try:
        for raw in process.stdout:
            value = parse_progress_time(raw)
            if value is not None:
                duration = value
    finally:
        process.stdout.close()
        code = process.wait()
    if code != 0 or duration <= 0:
        raise ValueError("无法解码 AAC 音频")
    return duration


def parse_duration(value: str) -> float | None:
    match = re.fullmatch(r"(\d+):(\d+):(\d+(?:\.\d+)?)", value.strip())
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def parse_channel_count(layout: str) -> int:
    normalized = layout.strip().lower()
    named = {
        "mono": 1, "stereo": 2, "2.1": 3, "3.0": 3, "3.0(back)": 3,
        "quad": 4, "4.0": 4, "5.0": 5, "5.0(side)": 5,
        "5.1": 6, "5.1(side)": 6, "6.0": 6, "6.0(front)": 6,
        "hexagonal": 6, "7.0": 7, "7.0(front)": 7,
        "7.1": 8, "7.1(wide)": 8, "7.1(wide-side)": 8, "octagonal": 8,
    }
    if normalized in named:
        return named[normalized]
    match = re.match(r"(\d+)\s+channels?", normalized)
    return int(match.group(1)) if match else 0


def probe_audio(path: str | Path, engine: Path | None = None) -> AudioInfo:
    source = Path(path)
    if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("不支持的音频格式")
    if not source.is_file():
        raise FileNotFoundError(source)
    engine = engine or require_engine().path
    try:
        process = subprocess.run(
            [str(engine), "-hide_banner", "-nostdin", "-i", str(source)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        details = process.stderr
        stream_match = re.search(r"Stream #0:\d+(?:\[[^\]]+\])?(?:\([^)]*\))?:\s*Audio:\s*([^\r\n]+)", details)
        if not stream_match:
            raise ValueError("无法读取音频信息")
        duration_match = re.search(r"Duration:\s*(\d+:\d+:\d+(?:\.\d+)?)", details)
        duration = parse_duration(duration_match.group(1)) if duration_match else None
        stream = stream_match.group(1)
        rate_match = re.search(r",\s*(\d+)\s*Hz", stream)
        sample_rate = int(rate_match.group(1)) if rate_match else 0
        layout_match = re.search(r",\s*(\d+\s*Hz),\s*([^,]+)", stream)
        channels = parse_channel_count(layout_match.group(2)) if layout_match else 0
        if duration is None or source.suffix.lower() == ".aac":
            # ADTS and some fragmented MP4 files lack a reliable container duration.
            duration = decoded_duration(source, engine)
        kind = source.suffix[1:].upper()
        if kind == "AIF":
            kind = "AIFF"
        if duration is None or not math.isfinite(duration) or duration <= 0:
            raise ValueError("音频时长无效")
        return AudioInfo(source.resolve(), duration, sample_rate, channels, kind)
    except Exception as exc:
        raise ValueError(f"无法读取音频：{source.name}") from exc


def collect_audio_paths(paths: Iterable[str | Path]) -> tuple[list[Path], int]:
    """Expand files/directories recursively; return (audio paths, unsupported file count)."""
    found: list[Path] = []
    unsupported_paths: dict[str, Path] = {}
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            for root, dirs, files in os.walk(path, followlinks=False):
                dirs.sort(key=str.casefold)
                for name in sorted(files, key=str.casefold):
                    child = Path(root) / name
                    if child.suffix.lower() in SUPPORTED_EXTENSIONS and child.is_file():
                        found.append(child.resolve())
                    elif child.is_file():
                        unsupported_paths.setdefault(os.path.normcase(str(child.resolve())), child)
        elif path.is_file():
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                found.append(path.resolve())
            else:
                unsupported_paths.setdefault(os.path.normcase(str(path.resolve())), path)
    # Stable de-duplication also handles differently cased Windows paths.
    unique: dict[str, Path] = {}
    for path in found:
        unique.setdefault(os.path.normcase(str(path)), path)
    return list(unique.values()), len(unsupported_paths)


def available_output_path(directory: Path, source: Path, semitones: int) -> Path:
    base = directory / f"{source.stem}{output_suffix(semitones)}{source.suffix.lower()}"
    candidate = base
    number = 2
    while candidate.exists():
        candidate = directory / f"{source.stem}{output_suffix(semitones)} ({number}){source.suffix.lower()}"
        number += 1
    return candidate


def encoder_options(extension: str) -> tuple[list[str], str]:
    ext = extension.lower()
    if ext == ".mp3":
        return ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"], "mp3"
    if ext == ".wav":
        return ["-c:a", "pcm_s24le"], "wav"
    if ext == ".flac":
        return ["-c:a", "flac", "-compression_level", "8", "-sample_fmt", "s32"], "flac"
    if ext in {".m4a", ".aac"}:
        return ["-c:a", "aac", "-b:a", "256k"], "ipod" if ext == ".m4a" else "adts"
    if ext == ".ogg":
        return ["-c:a", "libvorbis", "-q:a", "6"], "ogg"
    if ext == ".opus":
        return ["-c:a", "libopus", "-b:a", "192k", "-vbr", "on"], "opus"
    if ext == ".wma":
        return ["-c:a", "wmav2", "-b:a", "192k"], "asf"
    if ext in {".aiff", ".aif"}:
        return ["-c:a", "pcm_s24be"], "aiff"
    raise ValueError(f"暂不支持 {extension}")


def build_ffmpeg_command(info: AudioInfo, settings: ConversionSettings) -> tuple[list[str], Path]:
    destination_dir = settings.output_directory or info.path.parent
    destination_dir = destination_dir.expanduser().resolve()
    destination_dir.mkdir(parents=True, exist_ok=True)
    output = available_output_path(destination_dir, info.path, settings.semitones)
    temporary = output.with_name(f".{output.stem}.converting{output.suffix}")
    encoder, muxer = encoder_options(info.path.suffix)
    ratio = pitch_ratio(settings.semitones)
    # tempo is deliberately fixed at exactly 1.0. Pitch shifting therefore does not alter BPM.
    # Pad before the filter and trim afterwards: Rubber Band needs look-ahead samples,
    # and some transient-heavy material otherwise loses a few milliseconds at EOF.
    audio_filter = (
        "apad=pad_dur=1,"
        f"rubberband=tempo=1.0:pitch={ratio:.12f}:"
        "transients=crisp:detector=compound:phase=laminar:window=standard:"
        "smoothing=on:formant=preserved:pitchq=quality:channels=together,"
        f"atrim=duration={info.duration:.9f},asetpts=PTS-STARTPTS"
    )
    command = [
        str(settings.engine), "-hide_banner", "-nostdin", "-y",
        "-i", str(info.path), "-map", "0:a:0", "-vn", "-sn", "-dn",
        "-map_metadata", "0", "-map_chapters", "-1",
        "-af", audio_filter,
    ]
    if info.sample_rate:
        command += ["-ar", str(info.sample_rate)]
    if info.channels:
        command += ["-ac", str(info.channels)]
    command += encoder + [
        "-f", muxer, "-progress", "pipe:1", "-nostats", str(temporary)
    ]
    return command, output


def parse_progress_time(line: str) -> float | None:
    line = line.strip()
    if line.startswith("out_time_us="):
        try:
            return max(0.0, int(line.split("=", 1)[1]) / 1_000_000.0)
        except ValueError:
            return None
    if line.startswith("out_time_ms="):
        try:
            return max(0.0, int(line.split("=", 1)[1]) / 1_000_000.0)
        except ValueError:
            return None
    if line.startswith("out_time="):
        value = line.split("=", 1)[1]
        match = re.fullmatch(r"(\d+):(\d+):(\d+(?:\.\d+)?)", value)
        if match:
            hours, minutes, seconds = match.groups()
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    return None


def run_conversion(
    info: AudioInfo,
    settings: ConversionSettings,
    should_stop=lambda: False,
    progress_callback=None,
) -> ConversionResult:
    command, output = build_ffmpeg_command(info, settings)
    temporary = output.with_name(f".{output.stem}.converting{output.suffix}")
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert process.stdout is not None
    # Read stderr in a thread so a verbose FFmpeg error cannot fill the pipe and deadlock stdout.
    import threading
    error_lines: list[str] = []
    def read_errors() -> None:
        assert process.stderr is not None
        for raw in process.stderr:
            error_lines.append(raw.rstrip())
            if len(error_lines) > 80:
                del error_lines[:-40]
    error_thread = threading.Thread(target=read_errors, daemon=True)
    error_thread.start()
    try:
        for raw in process.stdout:
            if should_stop():
                process.terminate()
                break
            elapsed = parse_progress_time(raw)
            if elapsed is not None and progress_callback:
                progress_callback(min(99.0, elapsed / info.duration * 100.0))
        return_code = process.wait()
        error_thread.join(timeout=2)
        if should_stop():
            raise InterruptedError("转换已停止")
        if return_code != 0:
            detail = next(
                (line for line in reversed(error_lines) if "error" in line.lower() or "invalid" in line.lower()),
                error_lines[-1] if error_lines else f"FFmpeg 退出码 {return_code}",
            )
            raise RuntimeError(detail.strip()[:600])
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("处理引擎没有生成有效音频")
        os.replace(temporary, output)
        result_info = probe_audio(output, engine=settings.engine)
        # Container padding/codec delay is tolerated, but gross duration changes are rejected.
        tolerance = max(0.15, info.duration * 0.002)
        if abs(result_info.duration - info.duration) > tolerance:
            output.unlink(missing_ok=True)
            raise RuntimeError(
                f"时长校验失败：原 {info.duration:.3f} 秒，输出 {result_info.duration:.3f} 秒"
            )
        return ConversionResult(info.path, output, result_info.duration, settings.semitones)
    except BaseException:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        temporary.unlink(missing_ok=True)
        raise
    finally:
        process.stdout.close()
        if process.stderr:
            process.stderr.close()
