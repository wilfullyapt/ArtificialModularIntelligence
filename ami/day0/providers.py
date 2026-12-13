"""LLM provider registry — API keys in .env (no sudo).

Auth reality (2026): major providers ship **API keys** from a console.
True OAuth device-login for XAI/OpenAI/Anthropic is not a stable public
agent path without app client IDs. We:

  1. Open the provider console (browser) when requested
  2. Accept API key into ~/.ami/.env without echoing
  3. Write llm.backend / llm.model into config.yaml

Glass production default: xai (cloud). Local ollama remains supported.
"""

from __future__ import annotations

import re
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SUPPORTED = ("xai", "openai", "anthropic", "ollama")


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    env_key: Optional[str]
    default_model: str
    console_url: str
    notes: str


PROVIDERS: Dict[str, ProviderSpec] = {
    "xai": ProviderSpec(
        id="xai",
        label="xAI (Grok)",
        env_key="XAI_API_KEY",
        default_model="grok-2-latest",
        console_url="https://console.x.ai/",
        notes="Create an API key in the xAI console (OAuth login in browser → key). Paste key into AMI; we never print it.",
    ),
    "openai": ProviderSpec(
        id="openai",
        label="OpenAI",
        env_key="OPENAI_API_KEY",
        default_model="gpt-4o-mini",
        console_url="https://platform.openai.com/api-keys",
        notes="API key from OpenAI platform after account login.",
    ),
    "anthropic": ProviderSpec(
        id="anthropic",
        label="Anthropic (Claude)",
        env_key="ANTHROPIC_API_KEY",
        default_model="claude-sonnet-4-20250514",
        console_url="https://console.anthropic.com/settings/keys",
        notes="API key from Anthropic console after account login.",
    ),
    "ollama": ProviderSpec(
        id="ollama",
        label="Ollama (local)",
        env_key=None,
        default_model="llama3.2:1b",
        console_url="https://ollama.com/download",
        notes="No cloud key. Requires Ollama installed; use ami config models pull.",
    ),
}


def get_provider(backend: str) -> ProviderSpec:
    key = (backend or "").strip().lower()
    if key not in PROVIDERS:
        raise ValueError(f"unsupported provider '{backend}' (want: {', '.join(SUPPORTED)})")
    return PROVIDERS[key]


def list_providers() -> List[ProviderSpec]:
    return [PROVIDERS[k] for k in SUPPORTED]


def open_provider_console(backend: str) -> str:
    """Open browser to provider console (user OAuth happens there). Returns URL."""
    spec = get_provider(backend)
    if spec.id == "ollama":
        return spec.console_url
    try:
        webbrowser.open(spec.console_url)
    except Exception:
        pass
    return spec.console_url


_KEY_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def write_env_key(env_path: Path, key: str, value: str) -> None:
    """Set KEY=value in .env without logging value. Creates file if missing."""
    key = key.strip()
    value = value.strip().strip("\"'")
    if not key or not value:
        raise ValueError("env key and value required")
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    out: List[str] = []
    found = False
    for line in lines:
        m = _KEY_LINE.match(line.strip()) if line.strip() and not line.strip().startswith("#") else None
        if m and m.group(1) == key:
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        if out and out[-1].strip():
            out.append("")
        out.append(f"# set by ami config provider")
        out.append(f"{key}={value}")
    env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    try:
        env_path.chmod(0o600)
    except OSError:
        pass


def apply_provider_to_config(
    data: dict,
    backend: str,
    *,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> dict:
    """Write llm block for provider (reuses provider_setup apply_llm)."""
    from ami.day0.provider_setup import apply_llm_provider, apply_stt

    spec = get_provider(backend)
    use_model = (model or spec.default_model).strip()
    apply_llm_provider(data, backend=spec.id, model=use_model, base_url=base_url)
    apply_stt(data)  # ensure stt block
    return data
