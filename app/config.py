"""Application configuration and runtime paths."""
from __future__ import annotations

import secrets
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
USERS_FILE = DATA_DIR / "users.json"
USERS_DIR = DATA_DIR / "users"
VOICES_DIR = DATA_DIR / "voices"
WEB_DIR = ROOT_DIR / "web"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7

    TTS_BACKEND: str = "edge"

    # Orpheus backend (only consulted when TTS_BACKEND=orpheus)
    OLLAMA_URL: str = "http://localhost:11434/v1/completions"
    ORPHEUS_MODEL: str = "sematre/orpheus:ft-en-3b-q8_0"
    ORPHEUS_SNAC_PATH: str = "hubertsiuzdak/snac_24khz"
    ORPHEUS_TEMPERATURE: float = 0.6
    # Playback speed multiplier applied at encode time. 1.0 = native pace.
    # >1.0 speeds up playback (also raises pitch slightly); <1.0 slows down.
    ORPHEUS_SPEED_FACTOR: float = 1.0
    # Trim trailing silence below this absolute amplitude (0-1).
    ORPHEUS_TRIM_SILENCE_THRESHOLD: float = 0.012

    HOST: str = "0.0.0.0"
    PORT: int = 8000


settings = Settings()

if not settings.JWT_SECRET:
    settings.JWT_SECRET = secrets.token_urlsafe(48)
    print(
        "[itts] JWT_SECRET not set; generated an ephemeral one for this run. "
        "Set JWT_SECRET in .env to keep tokens valid across restarts."
    )


def ensure_dirs() -> None:
    """Create runtime directories on startup."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    USERS_DIR.mkdir(parents=True, exist_ok=True)
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
