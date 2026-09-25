"""Configuration loader utility for YAML configuration files."""

from pathlib import Path
from typing import Any, Dict
import yaml


def get_project_root() -> Path:
    """Return the absolute path to the project root directory."""
    return Path(__file__).resolve().parent.parent.parent


def load_yaml(file_path: str | Path) -> Dict[str, Any]:
    """Safely load a YAML configuration file.

    Args:
        file_path: Path to the YAML file (relative to project root or absolute).

    Returns:
        Parsed configuration dictionary.

    Raises:
        FileNotFoundError: If the config file does not exist.
        ValueError: If the YAML content is invalid.
    """
    path = Path(file_path)
    if not path.is_absolute():
        path = get_project_root() / path

    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected dictionary in {path}, got {type(data).__name__}")

    return data


def load_settings(config_path: str = "configs/settings.yaml") -> Dict[str, Any]:
    """Load application and hardware settings."""
    return load_yaml(config_path)


def load_zones_config(config_path: str = "configs/zones.yaml") -> Dict[str, Any]:
    """Load zone geometry and status definitions."""
    return load_yaml(config_path)


def load_events_config(config_path: str = "configs/events.yaml") -> Dict[str, Any]:
    """Load event triggers, cooldowns, and threshold rules."""
    return load_yaml(config_path)
