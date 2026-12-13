"""Provider + model setup helpers (pure-ish; no GUI).

Config SoR path is always ``{ami_home}/ami_config.yaml`` (default ``~/.ami/ami_config.yaml``).
Secrets stay in ``{ami_home}/.env`` — never printed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse


SUPPORTED_LLM_BACKENDS = ("ollama", "xai", "anthropic", "openai")
SUPPORTED_STT_BACKENDS = ("local", "google")

# Default Ollama OpenAI-compat base; native API is host without /v1
DEFAULT_OLLAMA_OPENAI = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_MODEL = "llama3.2:1b"
DEFAULT_STT_MODEL = "tiny"
# Glass production default cloud model (xAI)
DEFAULT_XAI_MODEL = "grok-2-latest"

CLOUD_KEY_BY_BACKEND = {
    "xai": "XAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
}


def ami_home_from_env(override: Optional[Path] = None) -> Path:
    from ami.day0.paths import ami_home

    return ami_home(override)


def config_path_for(ami_home: Path) -> Path:
    from ami.day0.paths import config_path_for as _cpf

    return _cpf(ami_home)


def env_path_for(ami_home: Path) -> Path:
    from ami.day0.paths import env_path_for as _epf

    return _epf(ami_home)


def models_dir_for(ami_home: Path) -> Path:
    """Local model cache root (OWW / future embeds). Whisper uses HF cache unless set."""
    return Path(ami_home) / "resources" / "models"


def ollama_native_base(openai_base_url: str) -> str:
    """http://host:11434/v1 → http://host:11434"""
    raw = (openai_base_url or DEFAULT_OLLAMA_OPENAI).strip().rstrip("/")
    if raw.endswith("/v1"):
        raw = raw[:-3]
    return raw.rstrip("/") or "http://127.0.0.1:11434"


def _http_json(
    url: str,
    *,
    method: str = "GET",
    body: Optional[Dict[str, Any]] = None,
    timeout: float = 5.0,
) -> Tuple[int, Any]:
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            code = getattr(resp, "status", 200) or 200
            if not raw:
                return int(code), None
            try:
                return int(code), json.loads(raw)
            except json.JSONDecodeError:
                return int(code), raw
    except urllib.error.HTTPError as exc:
        try:
            payload = exc.read().decode("utf-8", errors="replace")
            try:
                return int(exc.code), json.loads(payload)
            except json.JSONDecodeError:
                return int(exc.code), payload
        except Exception:
            return int(exc.code), str(exc)
    except Exception as exc:
        return 0, str(exc)


def apply_llm_provider(
    data: Dict[str, Any],
    *,
    backend: str,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    agent: Optional[str] = None,
) -> Dict[str, Any]:
    """Mutate config dict llm block; return data."""
    backend_l = backend.strip().lower()
    if backend_l not in SUPPORTED_LLM_BACKENDS:
        raise ValueError(f"unsupported llm backend '{backend}' (want: {', '.join(SUPPORTED_LLM_BACKENDS)})")
    llm = dict(data.get("llm") or {})
    llm["backend"] = backend_l
    if model:
        llm["model"] = model.strip()
    elif not llm.get("model"):
        llm["model"] = DEFAULT_OLLAMA_MODEL if backend_l == "ollama" else llm.get("model") or DEFAULT_OLLAMA_MODEL
    if base_url:
        llm["ollama_base_url"] = base_url.strip()
    elif backend_l == "ollama" and not llm.get("ollama_base_url"):
        llm["ollama_base_url"] = DEFAULT_OLLAMA_OPENAI
    if agent:
        llm["agent"] = agent.strip()
    elif not llm.get("agent"):
        llm["agent"] = "auto"
    data["llm"] = llm
    return data


def apply_stt(
    data: Dict[str, Any],
    *,
    backend: Optional[str] = None,
    model: Optional[str] = None,
    device: Optional[str] = None,
) -> Dict[str, Any]:
    stt = dict(data.get("stt") or {})
    if backend:
        b = backend.strip().lower()
        if b not in SUPPORTED_STT_BACKENDS:
            raise ValueError(f"unsupported stt backend '{backend}'")
        stt["backend"] = b
    if model:
        stt["model"] = model.strip()
    if device:
        stt["device"] = device.strip()
    if "backend" not in stt:
        stt["backend"] = "local"
    if "model" not in stt:
        stt["model"] = DEFAULT_STT_MODEL
    if "device" not in stt:
        stt["device"] = "cpu"
    data["stt"] = stt
    return data


@dataclass
class CheckItem:
    name: str
    ok: bool
    detail: str
    critical: bool = False


@dataclass
class ProviderReport:
    items: List[CheckItem] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(i.ok for i in self.items if i.critical)

    @property
    def warnings(self) -> List[CheckItem]:
        return [i for i in self.items if not i.ok and not i.critical]

    def add(self, name: str, ok: bool, detail: str, *, critical: bool = False) -> None:
        self.items.append(CheckItem(name=name, ok=ok, detail=detail, critical=critical))


def check_config_file(ami_home: Path) -> CheckItem:
    path = config_path_for(ami_home)
    if path.is_file():
        return CheckItem("config", True, str(path), critical=True)
    return CheckItem("config", False, f"MISSING {path} — run: ami setup", critical=True)


def check_ollama(
    *,
    openai_base_url: str,
    model: str,
    timeout: float = 3.0,
) -> List[CheckItem]:
    items: List[CheckItem] = []
    native = ollama_native_base(openai_base_url)
    # tags
    code, payload = _http_json(f"{native}/api/tags", timeout=timeout)
    if code == 0:
        items.append(
            CheckItem(
                "ollama",
                False,
                f"unreachable {native} ({payload}) — install/start Ollama or point llm.ollama_base_url",
                critical=True,
            )
        )
        return items
    if code != 200:
        items.append(CheckItem("ollama", False, f"HTTP {code} at {native}/api/tags", critical=True))
        return items
    items.append(CheckItem("ollama", True, f"up {native}", critical=True))

    names: List[str] = []
    if isinstance(payload, dict):
        for m in payload.get("models") or []:
            if isinstance(m, dict):
                n = m.get("name") or m.get("model")
                if n:
                    names.append(str(n))
    # model match: exact or tag prefix (llama3.2:1b vs llama3.2:1b-...)
    want = (model or "").strip()
    found = False
    if want:
        for n in names:
            if n == want or n.startswith(want + "-") or n.split(":")[0] == want.split(":")[0] and want in n:
                found = True
                break
            # also accept bare name match when want has tag
            if want.split(":")[0] and n.split(":")[0] == want.split(":")[0] and (
                ":" not in want or n == want or n.startswith(want)
            ):
                found = True
                break
        # stricter: exact or startswith want
        found = any(n == want or n.startswith(want) for n in names)
    items.append(
        CheckItem(
            "ollama_model",
            found,
            f"model '{want}' {'present' if found else 'MISSING — ami setup models pull ' + want} "
            f"(have: {', '.join(names[:8]) or 'none'})",
            critical=True,
        )
    )
    return items


def check_cloud_backend(backend: str, env_path: Path) -> List[CheckItem]:
    from .bootstrap import secrets_status

    key = CLOUD_KEY_BY_BACKEND.get(backend)
    items: List[CheckItem] = []
    items.append(CheckItem("llm_backend", True, backend, critical=False))
    if not key:
        items.append(CheckItem("llm_secrets", True, "no cloud key required", critical=False))
        return items
    st = secrets_status(env_path)
    keys_set = set(st.get("keys_set") or [])
    ok = key in keys_set
    items.append(
        CheckItem(
            "llm_secrets",
            ok,
            f"{key} {'set' if ok else 'MISSING in .env (value never shown)'}",
            critical=True,
        )
    )
    return items


def check_stt(data: Dict[str, Any], ami_home: Path) -> List[CheckItem]:
    stt = data.get("stt") or {}
    backend = str(stt.get("backend") or "local").lower()
    model = str(stt.get("model") or DEFAULT_STT_MODEL)
    items: List[CheckItem] = [
        CheckItem("stt_backend", True, f"{backend} model={model}", critical=False),
    ]
    if backend == "local":
        try:
            import faster_whisper  # noqa: F401

            items.append(CheckItem("stt_pkg", True, "faster_whisper importable", critical=False))
        except Exception:
            items.append(
                CheckItem(
                    "stt_pkg",
                    False,
                    "faster_whisper not installed — pip/uv install '.[stt]' (optional until voice)",
                    critical=False,
                )
            )
        # Cache dir note
        mdir = models_dir_for(ami_home)
        items.append(
            CheckItem(
                "stt_cache",
                True,
                f"local cache root {mdir} (whisper may also use HF_HOME)",
                critical=False,
            )
        )
    return items


def diagnose_provider(
    data: Dict[str, Any],
    *,
    ami_home: Path,
    probe_network: bool = True,
) -> ProviderReport:
    report = ProviderReport()
    cfg_item = check_config_file(ami_home)
    report.items.append(cfg_item)
    if not cfg_item.ok:
        return report

    llm = data.get("llm") or {}
    backend = str(llm.get("backend") or "ollama").strip().lower()
    model = str(llm.get("model") or DEFAULT_OLLAMA_MODEL).strip()
    base = str(llm.get("ollama_base_url") or DEFAULT_OLLAMA_OPENAI).strip()
    report.add("llm_backend", backend in SUPPORTED_LLM_BACKENDS, backend or "(unset)", critical=True)
    report.add("llm_model", bool(model), model or "(unset)", critical=True)

    env_p = env_path_for(ami_home)
    if backend == "ollama":
        if probe_network:
            for item in check_ollama(openai_base_url=base, model=model):
                report.items.append(item)
        else:
            report.add("ollama", True, f"probe skipped; base={ollama_native_base(base)}", critical=False)
    elif backend in ("xai", "anthropic", "openai"):
        for item in check_cloud_backend(backend, env_p):
            report.items.append(item)
    else:
        report.add("llm_backend", False, f"unknown backend {backend}", critical=True)

    for item in check_stt(data, ami_home):
        report.items.append(item)
    return report


def list_ollama_models(openai_base_url: str, *, timeout: float = 5.0) -> Tuple[bool, List[str], str]:
    native = ollama_native_base(openai_base_url)
    code, payload = _http_json(f"{native}/api/tags", timeout=timeout)
    if code != 200 or not isinstance(payload, dict):
        return False, [], f"cannot list models at {native} (code={code} {payload})"
    names: List[str] = []
    for m in payload.get("models") or []:
        if isinstance(m, dict):
            n = m.get("name") or m.get("model")
            if n:
                names.append(str(n))
    return True, names, native


def pull_ollama_model(
    model: str,
    *,
    openai_base_url: str = DEFAULT_OLLAMA_OPENAI,
    timeout: float = 600.0,
    use_cli: bool = True,
) -> Tuple[bool, str]:
    """
    Pull model via `ollama pull` when CLI exists, else native HTTP /api/pull stream.
    """
    model = (model or "").strip()
    if not model:
        return False, "model name required"

    if use_cli and shutil.which("ollama"):
        try:
            proc = subprocess.run(
                ["ollama", "pull", model],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if proc.returncode == 0:
                return True, f"pulled via ollama CLI: {model}"
            err = (proc.stderr or proc.stdout or "").strip()[:500]
            # fall through to HTTP
            cli_err = err or f"exit {proc.returncode}"
        except Exception as exc:
            cli_err = str(exc)
    else:
        cli_err = "ollama CLI not on PATH"

    native = ollama_native_base(openai_base_url)
    # Non-streaming pull for simplicity
    code, payload = _http_json(
        f"{native}/api/pull",
        method="POST",
        body={"name": model, "stream": False},
        timeout=timeout,
    )
    if code == 200:
        return True, f"pulled via API {native}: {model}"
    return False, f"pull failed for '{model}' (cli: {cli_err}; api HTTP {code}: {payload})"


def which_ollama() -> Optional[str]:
    return shutil.which("ollama")
