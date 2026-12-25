from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def env(name: str, default: str = ""):
    return field(default_factory=lambda: os.getenv(name, default))


@dataclass
class Settings:
    gemini_api_key: str = env("GEMINI_API_KEY")
    model: str = env("MODEL", "gemini-3.1-flash-lite,gemini-3.5-flash-lite")     # the next one is used when the first is busy
    base_url: str = env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")
    users: str = env("INSAF_USERS")                    # name:key,name:key. When set, the API needs one of the keys
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("INSAF_DATA_DIR", ROOT / "data")))
    seed_demo: bool = field(default_factory=lambda: os.getenv("INSAF_DEMO", "1") == "1")
