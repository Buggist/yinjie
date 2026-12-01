from __future__ import annotations

import array
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import audio_engine
from audio_engine import (
    ConversionSettings, available_output_path, build_ffmpeg_command,
    collect_audio_paths, parse_channel_count, parse_duration, pitch_ratio,
    probe_audio, run_conversion,
)


ENGINE = ROOT / "tools" / "ffmpeg.exe"
RATE = 44100


def make_test_wav(path: Path, seconds: float = 6.0) -> None:
    samples = array.array("h")
    rng = random.Random(20261127)
    total = int(RATE * seconds)
    beat = int(RATE * 0.5)
    for index in range(total):
        t = index / RATE
        local = index % beat
        value = 0.20 * math.sin(2 * math.pi * 440 * t)
        # Broadband decaying transient every 0.5 seconds gives a measurable beat
        # even when its tonal components move below the analysis high-pass filter.
        if local < int(RATE * 0.045):
            noise = rng.uniform(-1.0, 1.0)
            value += 0.55 * (0.7 * noise + 0.3 * math.sin(2 * math.pi * 1600 * t)) * math.exp(-local / (RATE * 0.009))
        samples.append(int(max(-1, min(1, value)) * 32767))
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(samples.tobytes())


def decode_float(path: Path, isolate_transients: bool = False) -> array.array:
    command = [str(ENGINE), "-v", "error", "-i", str(path), "-ar", str(RATE)]
    if isolate_transients:
        command += ["-af", "highpass=f=1200"]
    command += ["-f", "f32le", "-ac", "1", "pipe:1"]
    raw = subprocess.check_output(command)
    result = array.array("f")
    result.frombytes(raw)
    return result


def measure_frequency(samples: array.array, start: float, end: float) -> float:
    # Count upward crossings over a steady sine region. Interpolation reduces quantization error.
    begin = int(start * RATE)
    finish = int(end * RATE)
    crossings = []
    for index in range(begin + 1, finish):
        if samples[index - 1] <= 0 < samples[index] and samples[index + 1] > samples[index - 1]:
            fraction = -samples[index - 1] / (samples[index] - samples[index - 1])
            crossings.append(index - 1 + fraction)
    return (len(crossings) - 1) * RATE / (crossings[-1] - crossings[0])


def measure_tempo_period(samples: array.array) -> float:
    # Autocorrelation of the transient-energy envelope is insensitive to an individual
    # click's phase-vocoder smearing while directly measuring the repeat period (BPM).
    window = int(RATE * 0.01)
    energies = array.array("d", (
        sum(value * value for value in samples[begin:begin + window]) / window
        for begin in range(0, len(samples) - window, window)
    ))
    mean = sum(energies) / len(energies)
    centered = array.array("d", (value - mean for value in energies))
    scores = {}
    for lag in range(45, 56):  # 0.45–0.55 seconds
        scores[lag] = sum(centered[i] * centered[i + lag] for i in range(len(centered) - lag))
    return max(scores, key=scores.get) * window / RATE


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory(prefix="yinjie-tests-")
        cls.base = Path(cls.temp.name)
        cls.source = cls.base / "tone.wav"
        make_test_wav(cls.source)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def test_pitch_ratio_and_bounds(self) -> None:
        self.assertAlmostEqual(pitch_ratio(12), 2.0)
        self.assertAlmostEqual(pitch_ratio(-12), 0.5)
        self.assertAlmostEqual(pitch_ratio(0), 1.0)
        for value in (-13, 13):
            with self.assertRaises(ValueError):
                pitch_ratio(value)

    def test_command_keeps_tempo_exactly_one(self) -> None:
        command, _ = build_ffmpeg_command(
            probe_audio(self.source), ConversionSettings(3, self.base, ENGINE)
        )
        audio_filter = command[command.index("-af") + 1]
        self.assertIn("tempo=1.0", audio_filter)
        self.assertIn(f"pitch={pitch_ratio(3):.12f}", audio_filter)

    def test_metadata_parser_and_probe(self) -> None:
        self.assertEqual(parse_duration("01:02:03.50"), 3723.5)
        self.assertIsNone(parse_duration("N/A"))
        self.assertEqual(parse_channel_count("stereo"), 2)
        self.assertEqual(parse_channel_count("5.1(side)"), 6)
        self.assertEqual(parse_channel_count("8 channels"), 8)
        info = probe_audio(self.source, engine=ENGINE)
        self.assertEqual(info.sample_rate, RATE)
        self.assertEqual(info.channels, 1)
        self.assertAlmostEqual(info.duration, 6.0, delta=0.001)
        invalid = self.base / "invalid.mp3"
        invalid.write_bytes(b"not an audio file")
        with self.assertRaises(ValueError):
            probe_audio(invalid, engine=ENGINE)

    def test_pitch_and_beat_timing_at_limits(self) -> None:
        source_info = probe_audio(self.source)
        source_samples = decode_float(self.source, isolate_transients=True)
        source_period = measure_tempo_period(source_samples)
        self.assertAlmostEqual(source_period, 0.5, delta=0.01)
        for semitones, expected_hz in ((-12, 220.0), (12, 880.0)):
            with self.subTest(semitones=semitones):
                directory = self.base / f"shift-{semitones}"
                result = run_conversion(
                    source_info, ConversionSettings(semitones, directory, ENGINE)
                )
                samples = decode_float(result.output)
                actual_hz = measure_frequency(samples, 1.2, 1.4)
                self.assertAlmostEqual(actual_hz, expected_hz, delta=1.5)
                output_period = measure_tempo_period(
                    decode_float(result.output, isolate_transients=True)
                )
                self.assertAlmostEqual(output_period, source_period, delta=0.01)
                self.assertAlmostEqual(result.duration, source_info.duration, delta=0.001)

    def test_each_extra_format_is_usable(self) -> None:
        source_info = probe_audio(self.source)
        cases = (
            (".mp3", ["-c:a", "libmp3lame", "-b:a", "128k"], "mp3"),
            (".flac", ["-c:a", "flac"], "flac"),
            (".m4a", ["-c:a", "aac", "-b:a", "128k"], "ipod"),
            (".aac", ["-c:a", "aac", "-b:a", "128k"], "adts"),
            (".ogg", ["-c:a", "libvorbis"], "ogg"),
            (".opus", ["-c:a", "libopus", "-b:a", "96k"], "opus"),
            (".wma", ["-c:a", "wmav2", "-b:a", "128k"], "asf"),
            (".aiff", ["-c:a", "pcm_s16be"], "aiff"),
        )
        for extension, encoder, muxer in cases:
            with self.subTest(extension=extension):
                encoded = self.base / f"input{extension}"
                subprocess.run(
                    [str(ENGINE), "-v", "error", "-y", "-i", str(self.source),
                     *encoder, "-f", muxer, str(encoded)], check=True
                )
                info = probe_audio(encoded)
                result = run_conversion(
                    info, ConversionSettings(1, self.base / f"out-{extension[1:]}", ENGINE)
                )
                self.assertTrue(result.output.is_file())
                self.assertGreater(result.output.stat().st_size, 1000)
                self.assertAlmostEqual(result.duration, info.duration, delta=0.15)
                self.assertGreater(measure_frequency(decode_float(result.output), 1, 2), 455)

    def test_recursive_folder_and_deduplication(self) -> None:
        folder = self.base / "tree"
        (folder / "nested").mkdir(parents=True)
        shutil.copy2(self.source, folder / "one.wav")
        shutil.copy2(self.source, folder / "nested" / "two.wav")
        (folder / "note.txt").write_text("ignore", encoding="utf-8")
        files, unsupported = collect_audio_paths([folder, folder / "one.wav", folder])
        self.assertEqual(len(files), 2)
        self.assertEqual(unsupported, 1)

    def test_existing_outputs_are_never_overwritten(self) -> None:
        target = available_output_path(self.base, Path("song.wav"), -2)
        target.write_bytes(b"existing")
        again = available_output_path(self.base, Path("song.wav"), -2)
        self.assertNotEqual(target, again)
        self.assertEqual(target.read_bytes(), b"existing")


class EngineDiscoveryTests(unittest.TestCase):
    """FFmpeg is no longer bundled, so discovery and capability checks carry the whole load."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="yinjie-engine-")
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        audio_engine._capability_cache.clear()

    def fake_app(self, directory: Path):
        return patch.object(audio_engine, "app_directory", return_value=directory)

    def test_configured_path_wins_over_other_candidates(self) -> None:
        other = self.directory / "other"
        other.mkdir()
        shutil.copy2(ENGINE, other / "ffmpeg.exe")
        with patch.dict(os.environ, {}, clear=True), self.fake_app(self.directory):
            candidates = audio_engine.engine_candidates(other / "ffmpeg.exe")
        self.assertEqual(candidates[0], other / "ffmpeg.exe")

    def test_environment_variable_and_program_directory_are_searched(self) -> None:
        env_copy = self.directory / "env-ffmpeg.exe"
        shutil.copy2(ENGINE, env_copy)
        with patch.dict(os.environ, {"YINJIE_FFMPEG": str(env_copy)}), self.fake_app(self.directory):
            candidates = audio_engine.engine_candidates()
        self.assertEqual(candidates[0], env_copy)
        self.assertIn(self.directory / "ffmpeg.exe", candidates)

    def test_engine_next_to_the_app_is_found(self) -> None:
        shutil.copy2(ENGINE, self.directory / "ffmpeg.exe")
        with patch.dict(os.environ, {}, clear=True), self.fake_app(self.directory), \
                patch("audio_engine.shutil.which", return_value=None):
            info = audio_engine.find_engine()
        self.assertIsNotNone(info)
        self.assertEqual(info.path, self.directory / "ffmpeg.exe")
        self.assertTrue(info.usable)

    def test_a_real_binary_without_the_pitch_filter_is_rejected(self) -> None:
        shutil.copy2(ENGINE, self.directory / "ffmpeg.exe")
        with patch.dict(os.environ, {}, clear=True), self.fake_app(self.directory), \
                patch("audio_engine._has_pitch_filter", return_value=False), \
                patch("audio_engine.shutil.which", return_value=None):
            info = audio_engine.find_engine()
        self.assertIsNone(info)

    def test_an_unrelated_executable_is_not_reported_as_usable(self) -> None:
        info = audio_engine.engine_info(Path(sys.executable))
        self.assertFalse(info.usable)
        self.assertTrue(info.detail)

    def test_missing_file_is_reported_without_running_it(self) -> None:
        info = audio_engine.engine_info(self.directory / "not-here.exe")
        self.assertFalse(info.usable)
        self.assertEqual(info.detail, "文件不存在")

    def test_require_engine_explains_how_to_install_ffmpeg(self) -> None:
        broken = self.directory / "ffmpeg.exe"
        shutil.copy2(ENGINE, broken)
        with patch.dict(os.environ, {}, clear=True), self.fake_app(self.directory), \
                patch("audio_engine._has_pitch_filter", return_value=False), \
                patch("audio_engine.shutil.which", return_value=None):
            with self.assertRaises(audio_engine.EngineError) as caught:
                audio_engine.require_engine()
        self.assertIn("rubberband", caught.exception.message)
        self.assertIn("gyan.dev", caught.exception.guidance)


if __name__ == "__main__":
    unittest.main(verbosity=2)
