"""Pydantic models and enums for NeuralMesh."""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class TaskState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"


class ScheduleAlgorithm(str, Enum):
    ROUND_ROBIN = "round_robin"
    RESOURCE_AWARE = "resource_aware"


class WorkerStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"


class WorkerRegisterRequest(BaseModel):
    worker_id: Optional[str] = Field(default=None, max_length=64)
    hostname: str = Field(min_length=1, max_length=128)
    ip_address: Optional[str] = Field(default=None, max_length=64)
    platform: str = Field(default="unknown", max_length=128)
    logical_cores: int = Field(ge=1, le=1024)
    total_ram_gb: float = Field(gt=0, le=16384)
    cpu_percent: float = Field(ge=0, le=100)
    ram_percent: float = Field(ge=0, le=100)
    ram_available_gb: float = Field(ge=0, le=16384)
    process_pid: Optional[int] = Field(default=None, ge=0)
    process_cpu_percent: Optional[float] = Field(default=None, ge=0, le=100)
    process_ram_mb: Optional[float] = Field(default=None, ge=0)
    max_concurrency: int = Field(default=1, ge=1, le=64)
    model_name: str = Field(default="distilbert-sst2-onnx-int8", max_length=128)
    model_ready: bool = Field(default=True)
    deployment_mode: str = Field(default="local-multi-process", max_length=32)


class WorkerHeartbeatRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=64)
    cpu_percent: float = Field(ge=0, le=100)
    ram_percent: float = Field(ge=0, le=100)
    ram_available_gb: float = Field(ge=0, le=16384)
    process_cpu_percent: Optional[float] = Field(default=None, ge=0, le=100)
    process_ram_mb: Optional[float] = Field(default=None, ge=0)
    active_tasks: int = Field(ge=0, le=1024)
    model_ready: bool = Field(default=True)


class WorkerClaimRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=64)
    max_tasks: int = Field(default=1, ge=1, le=16)


class TaskResultRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=64)
    task_id: str = Field(min_length=1, max_length=64)
    attempt: int = Field(ge=1)
    success: bool = True
    label: Optional[str] = Field(default=None, max_length=64)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    scores: Optional[dict[str, float]] = None
    execution_time_ms: float = Field(ge=0.0)
    error: Optional[str] = Field(default=None, max_length=512)


class WorkerDisconnectRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(default="graceful_shutdown", max_length=128)


class SubmitJobRequest(BaseModel):
    texts: list[str] = Field(min_length=1)
    job_name: Optional[str] = Field(default=None, max_length=128)
    algorithm: Optional[ScheduleAlgorithm] = None
    source: str = Field(default="custom_text", max_length=32)

    @field_validator("texts")
    @classmethod
    def validate_texts(cls, value: list[str]) -> list[str]:
        cleaned = [str(item).strip() for item in value if str(item).strip()]
        if not cleaned:
            raise ValueError("At least one non-empty text entry is required.")
        return cleaned


class AlgorithmUpdateRequest(BaseModel):
    algorithm: ScheduleAlgorithm


class WorkerInfo(BaseModel):
    worker_id: str
    hostname: str
    ip_address: str
    platform: str
    status: WorkerStatus
    logical_cores: int
    total_ram_gb: float
    cpu_percent: float
    ram_percent: float
    ram_available_gb: float
    process_pid: Optional[int] = None
    process_cpu_percent: Optional[float] = None
    process_ram_mb: Optional[float] = None
    active_tasks: int
    max_concurrency: int
    completed_tasks: int
    failed_tasks: int
    avg_latency_ms: float
    model_name: str
    model_ready: bool
    deployment_mode: str
    resource_score: float
    last_heartbeat: float
    connected_at: float
    disconnected_at: Optional[float] = None


class JobSummary(BaseModel):
    job_id: str
    name: str
    source: str
    algorithm: str
    status: str
    total_tasks: int
    pending_tasks: int
    running_tasks: int
    retrying_tasks: int
    completed_tasks: int
    failed_tasks: int
    created_at: float
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    elapsed_seconds: Optional[float] = None
    throughput_tps: Optional[float] = None
    avg_latency_ms: Optional[float] = None
    worker_distribution: dict[str, int] = Field(default_factory=dict)


class EventItem(BaseModel):
    id: int
    timestamp: float
    level: str
    category: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)
