"""Local configuration helpers for the PhysioAI MVP.

This module loads a project-local .env file if present and provides
small helpers that other scripts can reuse without adding a dependency.
"""

from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
ENV_FILE = PROJECT_ROOT / ".env"


def load_env_file(env_file: Path = ENV_FILE) -> None:
    """Load simple KEY=VALUE pairs from a local .env file into os.environ."""
    if not env_file.exists():
        return

    with open(env_file, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def get_env_value(name: str, default: str = "") -> str:
    """Return an environment value after loading the local .env file."""
    load_env_file()
    return os.getenv(name, default).strip()


def get_groq_api_key() -> str:
    """Return the Groq API key from environment or local .env."""
    return get_env_value("GROQ_API_KEY")


def get_groq_model(default: str = "llama-3.1-8b-instant") -> str:
    """Return the Groq model name from environment or local .env."""
    return get_env_value("GROQ_MODEL", default)
