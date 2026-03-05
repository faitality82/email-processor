"""
Config Manager — JSON-based settings persistence.

Stores config in %APPDATA%/EmailProcessor/config.json on Windows.
Falls back to ~/.config/EmailProcessor/ on other platforms.
"""

import json
import os
from pathlib import Path

DEFAULTS = {
    "gmail_user": "",
    "gmail_app_password": "",
    "downloads_dir": "",
    "google_credentials_path": "credentials.json",
    "google_token_path": "token.json",
    "check_interval_minutes": 15,
    "log_file": "email_processor.jsonl",
}


def get_config_dir() -> Path:
    """Returns the config directory, creating it if needed."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        config_dir = Path(appdata) / "EmailProcessor"
    else:
        config_dir = Path.home() / ".config" / "EmailProcessor"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def _config_path() -> Path:
    return get_config_dir() / "config.json"


def load_config() -> dict:
    """Load config from JSON. Returns defaults if file is missing."""
    cfg = dict(DEFAULTS)
    path = _config_path()
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            cfg.update(saved)
        except (json.JSONDecodeError, OSError):
            pass  # corrupted file — use defaults
    return cfg


def save_config(cfg: dict) -> None:
    """Write config to JSON."""
    path = _config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
