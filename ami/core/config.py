""" Enhanced config module that manages interactions with config.yaml file with real-time updates """

import time
import shutil
from pathlib import Path
from functools import cached_property
from typing import Any, Dict, List, Optional, Callable, Tuple

import yaml
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

HEADSPACE_DIR_NAME = "headspaces"

def home_ami_dir() -> Path:
    """Device home: $AMI_HOME or ~/.ami — Config, Plugins, Env, Headspace Data, Logs."""
    import os

    env = os.environ.get("AMI_HOME", "").strip()
    if env:
        p = Path(env).expanduser()
    else:
        p = Path.home() / ".ami"
    p.mkdir(parents=True, exist_ok=True)
    return p

def get_config_filepath() -> Path:
    """Live device config: prefer ~/.ami/config.yaml (legacy ami_config.yaml still read)."""
    from ami.day0.paths import resolve_config_path

    return resolve_config_path(home_ami_dir())

class ConfigFileHandler(FileSystemEventHandler):
    """Handles file system events for the config file"""
    def __init__(self, config_instance):
        self.config_instance = config_instance
        self.last_modified = 0
        self.debounce_interval = 0.5  # seconds

    def on_modified(self, event):
        if not event.is_directory:
            current_time = time.time()
            if current_time - self.last_modified > self.debounce_interval:
                self.last_modified = current_time
                self.config_instance._reload_config()

class Config:
    """Enhanced Config class with file watching capabilities"""
    _instance = None
    _config_filepath: Optional[Path] = None
    _config: Dict = {}
    _count: int = 0
    _observers: List[Callable] = []
    _file_observer: Optional[Observer] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(Config, cls).__new__(cls)
            cls._config_filepath = get_config_filepath()
            cls._setup_file_watcher(cls._instance)
            cls._instance._load_config()
        cls._count += 1
        return cls._instance

    @classmethod
    def _setup_file_watcher(cls, instance):
        """Set up the file system watcher for the config file"""
        if cls._file_observer is None:
            cls._file_observer = Observer()
            event_handler = ConfigFileHandler(instance)
            cls._file_observer.schedule(
                event_handler,
                str(cls._config_filepath.parent),
                recursive=False
            )
            cls._file_observer.start()

    def _load_config(self):
        """Load the configuration from file"""
        if not self._config_filepath.exists():
            shutil.copy2(self.repo_root / "config_template.yaml", self._config_filepath)
        with open(self._config_filepath, 'r', encoding='utf-8') as file:
            try:
                self._config = yaml.safe_load(file)
            except yaml.YAMLError as exc:
                print(f"Error loading config: {exc}")

    def _reload_config(self):
        """Reload the configuration and notify observers"""
        old_config = self._config.copy()
        self._load_config()

        # Notify observers of changes
        for observer in self._observers:
            try:
                observer(old_config, self._config)
            except Exception as e:
                print(f"Error notifying observer: {e}")

    def add_observer(self, callback: Callable[[Dict, Dict], None]):
        """Add an observer to be notified of config changes

        Args:
            callback: Function that takes (old_config, new_config) as arguments
        """
        if callback not in self._observers:
            self._observers.append(callback)

    def remove_observer(self, callback: Callable[[Dict, Dict], None]):
        """Remove an observer"""
        if callback in self._observers:
            self._observers.remove(callback)

    def __getitem__(self, key: Any) -> Any:
        return self._config.get(key, None)

    def __contains__(self, key: Any) -> bool:
        return key in self._config

    def get(self, value: Any, default: Optional[Any]=None) -> Any:
        """Get a config value with a default fallback"""
        value = self[value]
        if value is None:
            return default
        return value

    @property
    def keys(self):
        """All the elements of the config"""
        return list(self._config.keys())

    @property
    def dict(self):
        """All the elements of the config as a dict"""
        return self._config.copy()  # Return a copy to prevent direct modification
    def __del__(self):
        """Cleanup the file observer when the config instance is destroyed"""
        if self._file_observer is not None:
            self._file_observer.stop()
            self._file_observer.join()

#---------------- LOGGING SPECIFIC

    @property
    def log_config(self):
        """Get the logger config according to the config"""
        log_config: Dict[str, Any] = self.get("logging", {})
        return {
            "stdout": log_config.get("stdout", True),
            "save_dir": self.data_dir / log_config.get("directory", "logs"),
            "log_level": log_config.get("log_level", "INFO"),
            "rotation": log_config.get("rotation", "1 day"),
            "retention": log_config.get("retention", "30 days"),
            "compression": log_config.get("compression", "gz")
        }

#---------------- REPO DIRECTORY PATHS

    @cached_property 
    def repo_root(self) -> Path:
        """Relative to this config.py file, the AMI root repo dir"""
        return Path(__file__).parent.parent.parent

    @cached_property
    def builtin_plugins(self) -> Path:
        """ Return the path where the built-in add-ons are """
        return self.repo_root / "ami" / "builtin"

#---------------- DATA DIRECTORY PATHS (~/.ami)

    @cached_property
    def data_dir(self) -> Path:
        """Device home (~/.ami or $AMI_HOME)."""
        return home_ami_dir()

    @cached_property
    def convos_dir(self) -> Path:
        p = self.data_dir / "conversations"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @cached_property
    def headspace_data_dir(self) -> Path:
        """Any files created/used by the headspace: ~/.ami/data/{headspace_name}"""
        p = self.data_dir / "data"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @cached_property
    def plugins_dir(self) -> Path:
        """Third-party plugins download/store."""
        p = self.data_dir / "plugins"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @cached_property
    def releases_dir(self) -> Path:
        """Side-by-side core releases for activate/rollback (appliance plane)."""
        p = self.data_dir / "releases"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @cached_property
    def environment_file(self) -> Path:
        """Location of the expected .env file."""
        return self.data_dir / ".env"

    @cached_property
    def oww_models_dir(self) -> Path:
        """Path for OWW models; create directory if missing."""
        models_dir = self.data_dir / "resources" / "models"
        models_dir.mkdir(parents=True, exist_ok=True)
        return models_dir

    @cached_property
    def ami_config_filepath(self) -> Path:
        """Live config (prefer config.yaml; seed from template if missing)."""
        path = get_config_filepath()
        if not path.exists():
            from ami.day0.paths import find_repo_template

            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(find_repo_template(self.repo_root), path)
        return path

    @property
    def plugin_metadata_filepath(self) -> Path:
        """Get the path to the addon metadata JSON file"""
        return self.data_dir / "plugin_config.json"

    @cached_property
    def enviornment_variables_filepath(self) -> Path:
        return self.data_dir / "env_var_keys"

#---------------- AI CONFIG

    @property
    def enabled_plugins(self) -> Tuple[str]:
        """ Get the enabled headspaces per the config as a tuple """
        return tuple(self.get('enabled_headspaces', default=[]))
    @property
    def enabled_headspaces(self) -> Tuple[str]:
        """ DEPRICATED """
        return self.enabled_plugins

    @property
    def server_port(self):
        """Get the server port per the config"""
        return self.get('port', "5000")

    @property
    def server_host(self):
        """Get the host per the config"""
        return self.get('host', "0.0.0.0")

    @property
    def hot_word(self) -> str:
        """ Get the Path for the hot word file """
        return self["hot_word"]

    @property
    def listening_patience(self):
        return self["listening_patience"]

    @property
    def listening_timeout(self):
        return self["listening_timeout"]

    @property
    def silence_threshold(self):
        return self["min_silence_threshold"]

    @property
    def detection_threshold(self):
        return self.get("detection_threshold", default=0.5)
