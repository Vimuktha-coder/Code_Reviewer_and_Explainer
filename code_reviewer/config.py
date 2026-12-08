"""Runtime configuration, read from environment variables (a .env file is supported)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

AVAILABLE_MODELS: tuple[str, ...] = ("openai/gpt-oss-20b")


@dataclass(frozen=True)
class Settings:
    api_key: str
    model: str
    max_chars: int
    min_chars: int
    timeout_s: float
    max_retries: int


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def get_settings() -> Settings:
    """Read settings fresh from the environment so tests and reruns see changes."""
    return Settings(
        api_key=os.getenv("GROQ_API_KEY", "").strip(),
        model=os.getenv("GROQ_MODEL", AVAILABLE_MODELS[0]),
        max_chars=_int_env("MAX_INPUT_CHARS", 10_000),
        min_chars=_int_env("MIN_INPUT_CHARS", 10),
        timeout_s=float(_int_env("REQUEST_TIMEOUT_S", 60)),
        max_retries=_int_env("API_MAX_RETRIES", 2),
    )
