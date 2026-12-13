"""Playback helpers that honor config.yaml audio.output_device_*.

TTS engines can call play_wav_bytes / play_wav_path so USB speakers
selected via `ami config audio` are used instead of the OS default.
"""

from __future__ import annotations

import wave
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional, Union

from ami.day0.audio_setup import resolve_output_device_index


def play_wav_path(
    path: Union[str, Path],
    *,
    audio_cfg: Optional[Dict[str, Any]] = None,
) -> None:
    """Play a WAV file through the configured PortAudio output device."""
    data = Path(path).read_bytes()
    play_wav_bytes(data, audio_cfg=audio_cfg)


def play_wav_bytes(
    wav_bytes: bytes,
    *,
    audio_cfg: Optional[Dict[str, Any]] = None,
) -> None:
    """Play in-memory WAV bytes via PortAudio (optional output_device_index)."""
    import pyaudio

    out_idx = resolve_output_device_index(audio_cfg)
    with wave.open(BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        rate = wf.getframerate()
        fmt = pyaudio.get_format_from_width(width)
        pa = pyaudio.PyAudio()
        try:
            open_kwargs: Dict[str, Any] = dict(
                format=fmt,
                channels=channels,
                rate=rate,
                output=True,
            )
            if out_idx is not None:
                open_kwargs["output_device_index"] = int(out_idx)
            stream = pa.open(**open_kwargs)
            try:
                chunk = 1024
                data = wf.readframes(chunk)
                while data:
                    stream.write(data)
                    data = wf.readframes(chunk)
            finally:
                stream.stop_stream()
                stream.close()
        finally:
            pa.terminate()


def resolve_output_from_config() -> Optional[int]:
    """Convenience: read live Config().get('audio') and resolve output index."""
    try:
        from ami.core import Config

        cfg = Config().get("audio", {}) or {}
        return resolve_output_device_index(cfg if isinstance(cfg, dict) else {})
    except Exception:
        return None
