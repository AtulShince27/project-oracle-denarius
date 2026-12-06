"""Environment configuration, validated at start-up."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_PORT = 8001


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    port: int = DEFAULT_PORT
    log_level: Literal["debug", "info", "warning", "error"] = "debug"
    log_json: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
