"""Configuration for the Blacklitt Accounting Sherlock system."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SherlockConfig:
    """Runtime configuration loaded from environment variables."""

    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    team_id: str = "TEAM_01"
    temperature: float = 0.1
    max_tokens: int = 8192
    request_timeout: float = 120.0
    max_retries: int = 3

    case_pack_dir: Path = Path("Blacklitt_Sherlock_Case_Pack")
    calibration_dir: Path = Path("Blacklitt_Sherlock_Case_Pack/calibration_packs")
    cache_dir: Path = Path("sherlock_cache")

    @classmethod
    def from_env(cls) -> "SherlockConfig":
        """Create configuration from environment variables (with optional .env)."""
        env_path = Path(".env")
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

        return cls(
            api_key=os.environ.get("OPENAI_API_KEY", ""),
            base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            team_id=os.environ.get("TEAM_ID", "TEAM_01"),
            temperature=float(os.environ.get("OPENAI_TEMPERATURE", "0.1")),
            max_tokens=int(os.environ.get("OPENAI_MAX_TOKENS", "8192")),
        )
