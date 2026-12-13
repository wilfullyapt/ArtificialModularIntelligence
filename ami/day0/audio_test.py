"""Mic + speaker hardware self-tests (no sudo).

Uses PortAudio devices resolved from config.yaml audio.* block.
"""

from __future__ import annotations

import math
import struct
import wave
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from ami.day0.audio_setup import (
    DEFAULT_AUDIO,
    resolve_input_device_index,
    resolve_output_device_index,
)
from ami.day0.audio_play import play_wav_bytes


@dataclass
class MicTestResult:
    ok: bool
    seconds: float
    sample_rate: int
    frames: int
    peak: float
    rms: float
    device_index: Optional[int]
    detail: str
    wav_path: Optional[Path] = None


@dataclass
class SpeakerTestResult:
    ok: bool
    seconds: float
    frequency_hz: float
    sample_rate: int
    device_index: Optional[int]
    detail: str


def _audio_cfg(cfg: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out = dict(DEFAULT_AUDIO)
    if cfg:
        out.update(cfg)
    return out


def generate_tone_wav_bytes(
    *,
    frequency_hz: float = 440.0,
    seconds: float = 0.8,
    sample_rate: int = 16000,
    amplitude: float = 0.35,
    channels: int = 1,
) -> bytes:
    """Synthesize a mono/stereo sine WAV in memory (16-bit PCM)."""
    seconds = max(0.05, float(seconds))
    sample_rate = int(sample_rate) if sample_rate else 16000
    channels = 1 if channels < 2 else 2
    n_frames = int(sample_rate * seconds)
    amp = max(0.01, min(0.95, float(amplitude)))
    frames: List[int] = []
    for i in range(n_frames):
        t = i / sample_rate
        # short fade in/out to avoid click
        env = 1.0
        fade = min(0.02, seconds / 4.0)
        if t < fade:
            env = t / fade
        elif t > seconds - fade:
            env = max(0.0, (seconds - t) / fade)
        sample = int(amp * env * 32767.0 * math.sin(2.0 * math.pi * frequency_hz * t))
        sample = max(-32767, min(32767, sample))
        if channels == 1:
            frames.append(sample)
        else:
            frames.extend([sample, sample])
    buf = BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * len(frames), *frames))
    return buf.getvalue()


def _pcm16_peak_rms(raw: bytes) -> Tuple[float, float]:
    if len(raw) < 2:
        return 0.0, 0.0
    n = len(raw) // 2
    samples = struct.unpack("<" + "h" * n, raw[: n * 2])
    if not samples:
        return 0.0, 0.0
    peak = max(abs(s) for s in samples) / 32767.0
    mean_sq = sum((s / 32767.0) ** 2 for s in samples) / len(samples)
    rms = math.sqrt(mean_sq)
    return peak, rms


def test_mic(
    audio_cfg: Optional[Dict[str, Any]] = None,
    *,
    seconds: float = 2.0,
    save_path: Optional[Union[str, Path]] = None,
) -> MicTestResult:
    """
    Open configured (or default) input device, capture `seconds` of audio,
    report peak/RMS. Optionally write WAV to save_path.
    """
    cfg = _audio_cfg(audio_cfg)
    seconds = max(0.2, float(seconds))
    rate = int(cfg.get("sample_rate") or 16000)
    channels = int(cfg.get("channels") or 1) or 1
    chunk = int(cfg.get("chunk") or 1280) or 1280
    in_idx = resolve_input_device_index(cfg)

    try:
        import pyaudio
    except Exception as exc:
        return MicTestResult(
            ok=False,
            seconds=seconds,
            sample_rate=rate,
            frames=0,
            peak=0.0,
            rms=0.0,
            device_index=in_idx,
            detail=f"pyaudio not importable: {exc}",
        )

    pa = pyaudio.PyAudio()
    stream = None
    try:
        open_kwargs: Dict[str, Any] = dict(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            frames_per_buffer=chunk,
        )
        if in_idx is not None:
            open_kwargs["input_device_index"] = int(in_idx)
        stream = pa.open(**open_kwargs)
        n_chunks = max(1, int((rate * seconds) / chunk))
        frames: List[bytes] = []
        for _ in range(n_chunks):
            frames.append(stream.read(chunk, exception_on_overflow=False))
        raw = b"".join(frames)
        peak, rms = _pcm16_peak_rms(raw)
        wav_out: Optional[Path] = None
        if save_path is not None:
            wav_out = Path(save_path).expanduser()
            wav_out.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(wav_out), "wb") as wf:
                wf.setnchannels(channels)
                wf.setsampwidth(2)
                wf.setframerate(rate)
                wf.writeframes(raw)

        # silence floor: very low rms → warn but still "ok" open path
        heard = rms >= 0.005 or peak >= 0.02
        detail = (
            f"captured {len(raw)} bytes over ~{seconds:.1f}s; "
            f"peak={peak:.3f} rms={rms:.3f}"
            + ("" if heard else " (near-silent — check mic gain/mute/USB)")
        )
        return MicTestResult(
            ok=True,
            seconds=seconds,
            sample_rate=rate,
            frames=len(raw) // 2,
            peak=peak,
            rms=rms,
            device_index=in_idx,
            detail=detail,
            wav_path=wav_out,
        )
    except Exception as exc:
        return MicTestResult(
            ok=False,
            seconds=seconds,
            sample_rate=rate,
            frames=0,
            peak=0.0,
            rms=0.0,
            device_index=in_idx,
            detail=f"mic open/capture failed: {exc}",
        )
    finally:
        if stream is not None:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass
        pa.terminate()


def test_speaker(
    audio_cfg: Optional[Dict[str, Any]] = None,
    *,
    seconds: float = 0.8,
    frequency_hz: float = 440.0,
) -> SpeakerTestResult:
    """Play a short sine beep on the configured (or default) output device."""
    cfg = _audio_cfg(audio_cfg)
    seconds = max(0.1, float(seconds))
    rate = int(cfg.get("sample_rate") or 16000)
    out_idx = resolve_output_device_index(cfg)
    try:
        wav = generate_tone_wav_bytes(
            frequency_hz=float(frequency_hz),
            seconds=seconds,
            sample_rate=rate,
            channels=1,
        )
        play_wav_bytes(wav, audio_cfg=cfg)
        return SpeakerTestResult(
            ok=True,
            seconds=seconds,
            frequency_hz=float(frequency_hz),
            sample_rate=rate,
            device_index=out_idx,
            detail=f"played {frequency_hz:.0f} Hz tone for {seconds:.1f}s",
        )
    except Exception as exc:
        return SpeakerTestResult(
            ok=False,
            seconds=seconds,
            frequency_hz=float(frequency_hz),
            sample_rate=rate,
            device_index=out_idx,
            detail=f"speaker playback failed: {exc}",
        )
