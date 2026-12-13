"""Tests for new organs + audio config helpers."""

from __future__ import annotations

from pathlib import Path

import yaml

from ami.cli import cmd_config_audio, cmd_setup_device
from ami.day0.audio_setup import apply_audio_config, match_device_by_name, AudioDevice
from ami.day0.device_setup import apply_device_profile


def test_glass_enables_family_organs():
    data: dict = {}
    apply_device_profile(data, "glass")
    enabled = data["enabled_headspaces"]
    for name in ("corespace", "markdown", "neighbors", "keeper", "hearth", "teacher"):
        assert name in enabled
    assert data["headspaces"]["enabled"] == enabled
    assert "hearth" in data["headspaces"]["sync"]
    assert "audio" in data


def test_apply_audio_config_indices():
    data: dict = {}
    apply_audio_config(data, input_index=2, output_index=3, input_name="USB Mic")
    assert data["audio"]["input_device_index"] == 2
    assert data["audio"]["output_device_index"] == 3
    assert data["audio"]["input_device_name"] == "USB Mic"


def test_match_device_by_name():
    devices = [
        AudioDevice(0, "Built-in", "ALSA", 1, 2, 44100),
        AudioDevice(1, "USB Audio Device", "ALSA", 1, 2, 48000),
    ]
    m = match_device_by_name(devices, "USB", want_input=True)
    assert m is not None and m.index == 1


def test_keeper_hearth_teacher_importable():
    from ami.builtin import keeper, hearth, teacher

    assert keeper.EXAMPLES
    assert hearth.EXAMPLES
    assert teacher.EXAMPLES
    assert keeper.Headspace is not None
    assert hearth.Headspace is not None
    assert teacher.Headspace is not None


def test_hearth_board_roundtrip(tmp_path: Path):
    from ami.builtin.hearth.headspace import HearthHeadspace

    hs = HearthHeadspace.__new__(HearthHeadspace)
    hs.__dict__["filespace"] = tmp_path / "hearth"
    (tmp_path / "hearth").mkdir(parents=True)
    assert "added" in hs.add_item("trash", owner="kid")
    assert "trash" in hs.list_board()
    assert "done" in hs.complete_item(0)


def test_teacher_lesson_seed(tmp_path: Path):
    from ami.builtin.teacher.headspace import TeacherHeadspace

    hs = TeacherHeadspace.__new__(TeacherHeadspace)
    hs.__dict__["filespace"] = tmp_path / "teacher"
    (tmp_path / "teacher").mkdir(parents=True)
    assert "welcome" in hs.list_lessons().lower() or "Welcome" in hs.start_lesson()
    assert "recorded" in hs.mark_lesson_done("welcome", speaker_id="child_a")
    assert "child_a" in hs.progress_for("child_a")


def test_cmd_setup_device_writes_config_yaml_and_organs(tmp_path: Path):
    home = tmp_path / "h"
    assert cmd_setup_device(profile="glass", ami_home=home) == 0
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["enabled_headspaces"] == data["headspaces"]["enabled"]
    assert (home / "data" / "keeper").is_dir()
    assert (home / "data" / "teacher").is_dir()
    assert "audio" in data


def test_cmd_config_audio_writes(tmp_path: Path):
    home = tmp_path / "a"
    assert cmd_setup_device(profile="glass", ami_home=home) == 0
    # indices only — no PortAudio required
    assert (
        cmd_config_audio(
            input_index=1,
            output_index=2,
            ami_home=home,
        )
        == 0
    )
    data = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
    assert data["audio"]["input_device_index"] == 1
    assert data["audio"]["output_device_index"] == 2


def test_generate_tone_wav_is_valid():
    import wave
    from io import BytesIO

    from ami.day0.audio_test import generate_tone_wav_bytes

    raw = generate_tone_wav_bytes(frequency_hz=880, seconds=0.1, sample_rate=16000)
    with wave.open(BytesIO(raw), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16000
        assert wf.getnframes() >= 1600


def test_pcm16_peak_rms_silence_and_tone():
    import struct

    from ami.day0.audio_test import _pcm16_peak_rms, generate_tone_wav_bytes
    import wave
    from io import BytesIO

    silence = struct.pack("<" + "h" * 100, *([0] * 100))
    peak, rms = _pcm16_peak_rms(silence)
    assert peak == 0.0 and rms == 0.0

    wav = generate_tone_wav_bytes(seconds=0.05, amplitude=0.5)
    with wave.open(BytesIO(wav), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    peak2, rms2 = _pcm16_peak_rms(frames)
    assert peak2 > 0.1
    assert rms2 > 0.05


def test_cli_audio_test_flags_parse():
    from ami.cli import build_parser

    p = build_parser()
    args = p.parse_args(["config", "audio", "--test-mic", "--seconds", "1.5", "--save", "/tmp/m.wav"])
    assert args.setup_cmd == "audio"
    assert args.test_mic is True
    assert args.seconds == 1.5
    assert args.save == "/tmp/m.wav"
    args2 = p.parse_args(["config", "audio", "--test-speaker", "--hz", "880"])
    assert args2.test_speaker is True
    assert args2.hz == 880.0
    args3 = p.parse_args(["setup", "audio", "--test"])
    assert args3.test is True


def test_cmd_config_audio_test_without_pyaudio_fails_gracefully(tmp_path: Path):
    """Without PortAudio, speaker/mic tests should exit non-zero, not crash."""
    home = tmp_path / "t"
    assert cmd_setup_device(profile="glass", ami_home=home) == 0
    # If pyaudio is missing, FAIL; if present with no devices, may also FAIL — either way no exception
    rc = cmd_config_audio(test_speaker=True, seconds=0.05, ami_home=home)
    assert rc in (0, 1)
