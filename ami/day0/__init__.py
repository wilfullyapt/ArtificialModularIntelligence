"""Day-zero kiosk bootstrap: config, secrets scaffold, provider setup, systemd unit text."""

from .bootstrap import (
    ENV_TEMPLATE,
    bootstrap,
    ensure_ami_home,
    ensure_config,
    ensure_env_scaffold,
    secrets_status,
)
from .provider_setup import (
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_OPENAI,
    apply_llm_provider,
    apply_stt,
    config_path_for,
    diagnose_provider,
    list_ollama_models,
    models_dir_for,
    pull_ollama_model,
)
from .systemd_unit import default_unit_path, render_user_unit

__all__ = [
    "ENV_TEMPLATE",
    "bootstrap",
    "ensure_ami_home",
    "ensure_config",
    "ensure_env_scaffold",
    "secrets_status",
    "render_user_unit",
    "default_unit_path",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OLLAMA_OPENAI",
    "apply_llm_provider",
    "apply_stt",
    "config_path_for",
    "diagnose_provider",
    "list_ollama_models",
    "models_dir_for",
    "pull_ollama_model",
]
