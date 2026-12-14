"""Application configuration loader with `.env` support."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(dotenv_path: Path) -> None:
    """Load simple KEY=VALUE entries from `.env` without overriding existing env vars."""
    if not dotenv_path.is_file():
        return
    try:
        for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        return


@dataclass(frozen=True)
class AppConfig:
    """Runtime settings for Zhidu TTS."""

    app_mode: str = "mock"  # "mock" | "live"
    max_workers: int = 4
    prefetch_window: int = 8
    sample_rate: int = 24000
    cache_dir: Path = PROJECT_ROOT / "cache"
    cache_max_items: int = 256
    output_dir: Path = PROJECT_ROOT / "output"
    default_narrator_voice: str = "zh-CN-YunjianNeural"

    @classmethod
    def from_env(cls, root: Path | None = None) -> "AppConfig":
        base = root or PROJECT_ROOT
        _load_dotenv(base / ".env")

        mode = os.getenv("APP_MODE", "mock").strip().lower()
        if mode not in {"mock", "live"}:
            mode = "mock"

        def _int_env(name: str, default: int, low: int, high: int) -> int:
            try:
                val = int(os.getenv(name, str(default)))
            except ValueError:
                return default
            return max(low, min(high, val))

        cache_raw = os.getenv("ZHIDU_CACHE_DIR", "cache").strip() or "cache"
        output_raw = os.getenv("ZHIDU_OUTPUT_DIR", "output").strip() or "output"
        cache_path = Path(cache_raw)
        if not cache_path.is_absolute():
            cache_path = base / cache_path
        output_path = Path(output_raw)
        if not output_path.is_absolute():
            output_path = base / output_path

        return cls(
            app_mode=mode,
            max_workers=_int_env("ZHIDU_MAX_WORKERS", 4, 1, 16),
            prefetch_window=_int_env("ZHIDU_PREFETCH_WINDOW", 8, 1, 32),
            sample_rate=_int_env("ZHIDU_SAMPLE_RATE", 24000, 8000, 48000),
            cache_dir=cache_path,
            cache_max_items=_int_env("ZHIDU_CACHE_MAX_ITEMS", 256, 16, 4096),
            output_dir=output_path,
            default_narrator_voice=os.getenv(
                "ZHIDU_DEFAULT_NARRATOR", "zh-CN-YunjianNeural"
            ).strip()
            or "zh-CN-YunjianNeural",
        )
