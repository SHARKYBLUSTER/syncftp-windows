"""
Configuration de l'application SyncFTP Windows
Utilise Pydantic Settings pour la validation
"""
import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


# Chemins de l'application
APP_DIR = Path(__file__).parent.parent
DATA_DIR = APP_DIR / "data"
LOGS_DIR = APP_DIR / "logs"
ICONS_DIR = APP_DIR / "icons"
CONFIG_FILE = DATA_DIR / "config.json"
DB_FILE = DATA_DIR / "syncftp.db"

# Créer les dossiers si nécessaire
for dir_path in [DATA_DIR, LOGS_DIR, ICONS_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Configuration de l'application"""

    # Application
    app_name: str = "SyncFTP"
    app_version: str = "1.0.0"
    debug: bool = False

    # Security
    encryption_key: str = Field(default="change-me-in-production-32-chars!")

    # Sync settings
    max_concurrent_transfers: int = 3
    default_timeout: int = 300
    max_retry_attempts: int = 3
    chunk_size: int = 8192

    # Logging
    log_level: str = "INFO"
    log_file: Path = LOGS_DIR / "syncftp.log"
    max_log_size_mb: int = 10
    log_retention_days: int = 30

    # Web config (optionnel)
    web_enabled: bool = True
    web_host: str = "127.0.0.1"
    web_port: int = 8765

    # Chemins
    data_dir: Path = DATA_DIR
    db_file: Path = DB_FILE

    class Config:
        env_file = DATA_DIR / ".env"
        env_file_encoding = "utf-8"


# Instance globale des settings
settings = Settings()


def get_settings() -> Settings:
    """Retourne les settings"""
    return settings
