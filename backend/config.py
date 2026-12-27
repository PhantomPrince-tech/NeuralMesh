"""Environment-backed configuration for the NeuralMesh coordinator."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return float(raw)


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    return (PROJECT_ROOT / p).resolve()


@dataclass
class Settings:
    host: str = field(default_factory=lambda: os.getenv("NEURALMESH_HOST", "127.0.0.1").strip())
    port: int = field(default_factory=lambda: _get_int("NEURALMESH_PORT", 8000))
    lan_mode: bool = field(default_factory=lambda: _get_bool("NEURALMESH_LAN_MODE", False))
    worker_token: str = field(default_factory=lambda: os.getenv("NEURALMESH_WORKER_TOKEN", "").strip())

    default_algorithm: str = field(
        default_factory=lambda: os.getenv("NEURALMESH_DEFAULT_ALGORITHM", "resource_aware").strip()
    )
    heartbeat_interval: float = field(default_factory=lambda: _get_float("NEURALMESH_HEARTBEAT_INTERVAL", 2.0))
    heartbeat_timeout: float = field(default_factory=lambda: _get_float("NEURALMESH_HEARTBEAT_TIMEOUT", 6.0))
    task_lease_seconds: float = field(default_factory=lambda: _get_float("NEURALMESH_TASK_LEASE_SECONDS", 15.0))
    max_retries: int = field(default_factory=lambda: _get_int("NEURALMESH_MAX_RETRIES", 3))
    monitor_interval: float = field(default_factory=lambda: _get_float("NEURALMESH_MONITOR_INTERVAL", 1.0))

    db_path: Path = field(default_factory=lambda: _resolve_path(os.getenv("NEURALMESH_DB_PATH", "data/neuralmesh.db")))
    model_dir: Path = field(default_factory=lambda: _resolve_path(os.getenv("NEURALMESH_MODEL_DIR", "models")))
    max_csv_bytes: int = field(default_factory=lambda: _get_int("NEURALMESH_MAX_CSV_BYTES", 5 * 1024 * 1024))
    max_csv_rows: int = field(default_factory=lambda: _get_int("NEURALMESH_MAX_CSV_ROWS", 5000))
    max_batch_texts: int = field(default_factory=lambda: _get_int("NEURALMESH_MAX_BATCH_TEXTS", 5000))

    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv(
                "NEURALMESH_CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            ).split(",")
            if o.strip()
        ]
    )

    def effective_host(self) -> str:
        if self.lan_mode:
            return "0.0.0.0"
        return self.host or "127.0.0.1"

    def validate_security(self) -> None:
        if self.default_algorithm not in {"round_robin", "resource_aware"}:
            raise ValueError(
                f"Invalid NEURALMESH_DEFAULT_ALGORITHM={self.default_algorithm!r}. "
                "Must be 'round_robin' or 'resource_aware'."
            )
        if self.lan_mode and not self.worker_token:
            raise ValueError(
                "LAN mode requires NEURALMESH_WORKER_TOKEN to be set to a non-empty secret. "
                "Set it in .env or environment before enabling NEURALMESH_LAN_MODE=true."
            )
        if self.effective_host() == "0.0.0.0" and not self.worker_token:
            raise ValueError(
                "Binding to 0.0.0.0 requires NEURALMESH_WORKER_TOKEN for worker authentication."
            )
