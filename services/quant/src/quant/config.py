"""Environment configuration, validated at start-up."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_PORT = 8001
# services/quant/data/ is git-ignored: market data never enters git (rule 9).
DEFAULT_LAKE_COPY_DIR = Path(__file__).resolve().parents[2] / "data" / "lake"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    port: int = DEFAULT_PORT
    log_level: Literal["debug", "info", "warning", "error"] = "debug"
    log_json: bool = False
    lake_copy_dir: Path = DEFAULT_LAKE_COPY_DIR


@lru_cache
def get_settings() -> Settings:
    return Settings()
