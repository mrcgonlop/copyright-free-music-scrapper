from pathlib import Path

import yaml
from pydantic_settings import BaseSettings


class AppConfig(BaseSettings):
    download_root: Path = Path("downloads")
    database_url: str = "sqlite:///music_library.db"
    host: str = "127.0.0.1"
    port: int = 8000
    request_delay_seconds: float = 1.0
    download_concurrency: int = 3
    user_agent: str = "MusicScraper/1.0 (personal library tool)"

    # API keys for sources (get free keys from their developer portals)
    jamendo_client_id: str = ""
    freesound_api_key: str = ""

    model_config = {
        "env_prefix": "MUSIC_",
        "env_file": ".env",
        "extra": "ignore",
    }


def load_config(config_path: str = "config/settings.yaml") -> AppConfig:
    """Load config from YAML file, with .env overrides."""
    overrides: dict = {}
    path = Path(config_path)
    if path.exists():
        with open(path) as f:
            overrides = yaml.safe_load(f) or {}
    return AppConfig(**overrides)
