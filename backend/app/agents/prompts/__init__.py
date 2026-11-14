"""Versioned prompts. File name = <name>_<version>.md; the version is recorded on every run/trace."""

from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent


@lru_cache
def load_prompt(name: str, version: str) -> str:
    return (_DIR / f"{name}_{version}.md").read_text(encoding="utf-8").strip()
