"""USB / ALSA / PortAudio device selection for AMI glass (no sudo).

Config block (SoR in ~/.ami/config.yaml):

  audio:
    sample_rate: 16000
    channels: 1
    input_device_index: null    # PortAudio index, or null = system default
    output_device_index: null
    input_device_name: \"\"       # optional substring match if index null
    output_device_name: \"\"
    host_api: null             # optional PortAudio host API name filter

Listener opens mic with input_device_index when set.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_AUDIO: Dict[str, Any] = {
    "sample_rate": 16000,
    "channels": 1,
    "chunk": 1280,
    "input_device_index": None,
    "output_device_index": None,
    "input_device_name": "",
    "output_device_name": "",
    "host_api": None,
}


@dataclass
class AudioDevice:
    index: int
    name: str
    host_api: str
    max_input_channels: int
    max_output_channels: int
    default_sample_rate: float

    @property
    def is_input(self) -> bool:
        return self.max_input_channels > 0

    @property
    def is_output(self) -> bool:
        return self.max_output_channels > 0


def list_audio_devices() -> Tuple[bool, List[AudioDevice], str]:
    """Enumerate PortAudio devices. Returns (ok, devices, error_detail)."""
    try:
        import pyaudio
    except Exception as exc:
        return False, [], f"pyaudio not importable: {exc}"

    pa = pyaudio.PyAudio()
    devices: List[AudioDevice] = []
    try:
        n = pa.get_device_count()
        for i in range(n):
            try:
                info = pa.get_device_info_by_index(i)
            except Exception:
                continue
            try:
                api = pa.get_host_api_info_by_index(int(info.get("hostApi", 0))).get("name", "")
            except Exception:
                api = ""
            devices.append(
                AudioDevice(
                    index=i,
                    name=str(info.get("name") or f"device-{i}"),
                    host_api=str(api),
                    max_input_channels=int(info.get("maxInputChannels") or 0),
                    max_output_channels=int(info.get("maxOutputChannels") or 0),
                    default_sample_rate=float(info.get("defaultSampleRate") or 0.0),
                )
            )
    finally:
        pa.terminate()
    return True, devices, ""


def match_device_by_name(
    devices: List[AudioDevice],
    name_substr: str,
    *,
    want_input: bool = False,
    want_output: bool = False,
) -> Optional[AudioDevice]:
    needle = (name_substr or "").strip().lower()
    if not needle:
        return None
    for d in devices:
        if needle not in d.name.lower():
            continue
        if want_input and not d.is_input:
            continue
        if want_output and not d.is_output:
            continue
        return d
    return None


def apply_audio_config(
    data: Dict[str, Any],
    *,
    input_index: Optional[int] = None,
    output_index: Optional[int] = None,
    input_name: Optional[str] = None,
    output_name: Optional[str] = None,
    sample_rate: Optional[int] = None,
) -> Dict[str, Any]:
    audio = dict(DEFAULT_AUDIO)
    audio.update(data.get("audio") or {})
    if input_index is not None:
        audio["input_device_index"] = input_index
    if output_index is not None:
        audio["output_device_index"] = output_index
    if input_name is not None:
        audio["input_device_name"] = input_name
    if output_name is not None:
        audio["output_device_name"] = output_name
    if sample_rate is not None:
        audio["sample_rate"] = int(sample_rate)
    data["audio"] = audio
    return data


def resolve_input_device_index(audio_cfg: Optional[Dict[str, Any]] = None) -> Optional[int]:
    """Resolve PortAudio input index from config (index wins; else name match)."""
    cfg = dict(DEFAULT_AUDIO)
    if audio_cfg:
        cfg.update(audio_cfg)
    idx = cfg.get("input_device_index")
    if idx is not None and str(idx).strip() != "":
        try:
            return int(idx)
        except (TypeError, ValueError):
            pass
    name = str(cfg.get("input_device_name") or "").strip()
    if not name:
        return None
    ok, devices, _ = list_audio_devices()
    if not ok:
        return None
    match = match_device_by_name(devices, name, want_input=True)
    return match.index if match else None


def resolve_output_device_index(audio_cfg: Optional[Dict[str, Any]] = None) -> Optional[int]:
    cfg = dict(DEFAULT_AUDIO)
    if audio_cfg:
        cfg.update(audio_cfg)
    idx = cfg.get("output_device_index")
    if idx is not None and str(idx).strip() != "":
        try:
            return int(idx)
        except (TypeError, ValueError):
            pass
    name = str(cfg.get("output_device_name") or "").strip()
    if not name:
        return None
    ok, devices, _ = list_audio_devices()
    if not ok:
        return None
    match = match_device_by_name(devices, name, want_output=True)
    return match.index if match else None
