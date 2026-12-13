"""Day-zero kiosk bootstrap: config, secrets scaffold, provider setup, systemd unit text."""

from .bootstrap import (
    ENV_TEMPLATE,
    bootstrap,
    ensure_ami_home,
    ensure_config,
    ensure_env_scaffold,
    secrets_status,
)
from .device_setup import (
    DEFAULT_PROFILE,
    DEVICE_PROFILES,
    apply_device_profile,
    apply_sync_provider,
    ensure_headspace_data_dirs,
    get_profile,
    list_profile_ids,
    validate_device_headspaces,
    validate_sync_config,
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
from .audio_setup import (
    DEFAULT_AUDIO,
    apply_audio_config,
    list_audio_devices,
    resolve_input_device_index,
    resolve_output_device_index,
)

__all__ = [
    "DEFAULT_AUDIO",
    "apply_audio_config",
    "list_audio_devices",
    "resolve_input_device_index",
    "resolve_output_device_index",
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
    "DEFAULT_PROFILE",
    "DEVICE_PROFILES",
    "apply_device_profile",
    "apply_sync_provider",
    "apply_llm_provider",
    "apply_stt",
    "config_path_for",
    "diagnose_provider",
    "ensure_headspace_data_dirs",
    "get_profile",
    "list_ollama_models",
    "list_profile_ids",
    "models_dir_for",
    "pull_ollama_model",
    "validate_device_headspaces",
    "validate_sync_config",
]
