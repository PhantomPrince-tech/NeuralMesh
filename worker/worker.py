"""Standalone NeuralMesh worker process.

Connects to a NeuralMesh coordinator, reports real CPU/RAM telemetry via psutil,
claims assigned inference tasks, runs local ONNX Runtime sentiment analysis,
returns results with execution time, and automatically reconnects after transient errors.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT_DIR = Path(__file__).resolve().parent
# Avoid shadowing the `worker` package with `worker/worker.py` when launched directly.
sys.path = [p for p in sys.path if Path(p or ".").resolve() != _SCRIPT_DIR]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env", override=False)

from worker.inference import DEFAULT_MODEL_DIR, ModelUnavailableError, SentimentInferenceEngine
from worker.metrics import collect_system_metrics, prime_cpu_percent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("neuralmesh.worker")


def _infer_deployment_mode(coordinator_url: str, explicit_mode: Optional[str]) -> str:
    if explicit_mode in {"local-multi-process", "lan-distributed"}:
        return explicit_mode
    host = (urlparse(coordinator_url).hostname or "127.0.0.1").lower()
    if host in {"127.0.0.1", "localhost", "::1"}:
        return "local-multi-process"
    return "lan-distributed"


class NeuralMeshWorker:
    def __init__(
        self,
        coordinator_url: str,
        worker_id: Optional[str] = None,
        auth_token: str = "",
        model_dir: Path = DEFAULT_MODEL_DIR,
        ort_threads: int = 1,
        max_concurrency: int = 1,
        poll_interval: float = 0.08,
        deployment_mode: Optional[str] = None,
    ) -> None:
        self.coordinator_url = coordinator_url.rstrip("/")
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:6]}"
        self.auth_token = auth_token.strip()
        self.max_concurrency = max(1, int(max_concurrency))
        self.poll_interval = max(0.02, float(poll_interval))
        self.deployment_mode = _infer_deployment_mode(self.coordinator_url, deployment_mode)

        self.engine = SentimentInferenceEngine(model_dir=model_dir, ort_threads=ort_threads)
        self._heartbeat_interval = 2.0
        self._stop_event = threading.Event()
        self._active_lock = threading.Lock()
        self._active_tasks = 0
        self._registered = False
        self._headers = {"X-NeuralMesh-Token": self.auth_token} if self.auth_token else {}
        self._http = httpx.Client(
            base_url=self.coordinator_url,
            headers=self._headers,
            timeout=httpx.Timeout(10.0, connect=5.0),
        )
        self._hb_thread: Optional[threading.Thread] = None

    def _set_active(self, delta: int) -> None:
        with self._active_lock:
            self._active_tasks = max(0, self._active_tasks + delta)

    def _get_active(self) -> int:
        with self._active_lock:
            return self._active_tasks

    def load_model(self) -> None:
        logger.info("[%s] Loading local ONNX sentiment model from %s ...", self.worker_id, self.engine.model_dir)
        self.engine.load()
        warmup_ms = self.engine.warmup()
        logger.info("[%s] Model ready (%s). Warmup inference took %.1f ms.", self.worker_id, self.engine.model_name, warmup_ms)

    def register(self) -> bool:
        metrics = collect_system_metrics()
        payload = {
            "worker_id": self.worker_id,
            "hostname": metrics["hostname"],
            "ip_address": metrics["ip_address"],
            "platform": metrics["platform"],
            "logical_cores": metrics["logical_cores"],
            "total_ram_gb": metrics["total_ram_gb"],
            "cpu_percent": metrics["cpu_percent"],
            "ram_percent": metrics["ram_percent"],
            "ram_available_gb": metrics["ram_available_gb"],
            "process_pid": metrics["process_pid"],
            "process_cpu_percent": metrics["process_cpu_percent"],
            "process_ram_mb": metrics["process_ram_mb"],
            "max_concurrency": self.max_concurrency,
            "model_name": self.engine.model_name,
            "model_ready": self.engine.is_ready,
            "deployment_mode": self.deployment_mode,
        }
        try:
            resp = self._http.post("/api/worker/register", json=payload)
            if resp.status_code == 401:
                logger.error("[%s] Authentication failed (HTTP 401). Check NEURALMESH_WORKER_TOKEN.", self.worker_id)
                return False
            resp.raise_for_status()
            data = resp.json()
            self._heartbeat_interval = float(data.get("heartbeat_interval", 2.0))
            self._registered = True
            logger.info(
                "[%s] Registered with coordinator at %s (mode=%s, hb=%.1fs).",
                self.worker_id,
                self.coordinator_url,
                data.get("deployment_mode", self.deployment_mode),
                self._heartbeat_interval,
            )
            return True
        except Exception as exc:
            self._registered = False
            logger.warning("[%s] Unable to register with coordinator (%s): %s", self.worker_id, self.coordinator_url, exc)
            return False

    def _heartbeat_loop(self) -> None:
        while not self._stop_event.wait(self._heartbeat_interval):
            if not self._registered:
                continue
            metrics = collect_system_metrics()
            payload = {
                "worker_id": self.worker_id,
                "cpu_percent": metrics["cpu_percent"],
                "ram_percent": metrics["ram_percent"],
                "ram_available_gb": metrics["ram_available_gb"],
                "process_cpu_percent": metrics["process_cpu_percent"],
                "process_ram_mb": metrics["process_ram_mb"],
                "active_tasks": self._get_active(),
                "model_ready": self.engine.is_ready,
            }
            try:
                resp = self._http.post("/api/worker/heartbeat", json=payload)
                if resp.status_code == 404:
                    logger.warning("[%s] Coordinator lost worker registration; will re-register.", self.worker_id)
                    self._registered = False
                elif resp.status_code == 401:
                    logger.error("[%s] Heartbeat rejected (HTTP 401). Check auth token.", self.worker_id)
                else:
                    resp.raise_for_status()
            except Exception as exc:
                logger.warning("[%s] Heartbeat failed: %s", self.worker_id, exc)
                self._registered = False

    def _execute_task(self, task: dict) -> None:
        task_id = task["task_id"]
        attempt = int(task["attempt"])
        text = task["text"]
        self._set_active(1)
        try:
            prediction = self.engine.predict(text)
            result_payload = {
                "worker_id": self.worker_id,
                "task_id": task_id,
                "attempt": attempt,
                "success": True,
                "label": prediction["label"],
                "confidence": prediction["confidence"],
                "scores": prediction["scores"],
                "execution_time_ms": prediction["execution_time_ms"],
                "error": None,
            }
        except Exception as exc:
            logger.warning("[%s] Inference error on task %s: %s", self.worker_id, task_id, exc)
            result_payload = {
                "worker_id": self.worker_id,
                "task_id": task_id,
                "attempt": attempt,
                "success": False,
                "label": None,
                "confidence": None,
                "scores": None,
                "execution_time_ms": 0.0,
                "error": str(exc)[:500],
            }
        finally:
            self._set_active(-1)

        try:
            resp = self._http.post("/api/worker/result", json=result_payload)
            resp.raise_for_status()
        except Exception as exc:
            logger.warning("[%s] Failed to submit result for %s: %s", self.worker_id, task_id, exc)
            self._registered = False

    def stop(self, reason: str = "graceful_shutdown") -> None:
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        if self._registered:
            try:
                self._http.post(
                    "/api/worker/disconnect",
                    json={"worker_id": self.worker_id, "reason": reason},
                    timeout=3.0,
                )
            except Exception:
                pass
        if self._hb_thread and self._hb_thread.is_alive():
            self._hb_thread.join(timeout=2.0)
        self._http.close()
        logger.info("[%s] Worker stopped.", self.worker_id)

    def run(self) -> int:
        prime_cpu_percent()
        try:
            self.load_model()
        except ModelUnavailableError as exc:
            logger.error("[%s] %s", self.worker_id, exc)
            return 2

        self._hb_thread = threading.Thread(
            target=self._heartbeat_loop,
            name=f"hb-{self.worker_id}",
            daemon=True,
        )
        self._hb_thread.start()

        backoff = 1.0
        while not self._stop_event.is_set():
            if not self._registered:
                if self.register():
                    backoff = 1.0
                else:
                    self._stop_event.wait(backoff)
                    backoff = min(10.0, backoff * 1.5)
                    continue

            try:
                resp = self._http.post(
                    "/api/worker/claim",
                    json={"worker_id": self.worker_id, "max_tasks": self.max_concurrency},
                )
                if resp.status_code == 404:
                    self._registered = False
                    continue
                if resp.status_code == 401:
                    logger.error("[%s] Claim rejected (HTTP 401). Check auth token.", self.worker_id)
                    self._stop_event.wait(5.0)
                    continue
                resp.raise_for_status()
                tasks = resp.json().get("tasks", [])
                if not tasks:
                    self._stop_event.wait(self.poll_interval)
                    continue
                for task in tasks:
                    if self._stop_event.is_set():
                        break
                    self._execute_task(task)
            except Exception as exc:
                logger.warning("[%s] Connection error while polling tasks: %s. Reconnecting...", self.worker_id, exc)
                self._registered = False
                self._stop_event.wait(backoff)
                backoff = min(10.0, backoff * 1.5)

        return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NeuralMesh standalone CPU AI inference worker")
    parser.add_argument(
        "--coordinator",
        default=os.getenv("NEURALMESH_COORDINATOR_URL", "http://127.0.0.1:8000"),
        help="Coordinator base URL (e.g. http://127.0.0.1:8000 or http://192.168.1.50:8000)",
    )
    parser.add_argument(
        "--worker-id",
        default=None,
        help="Optional unique worker ID (auto-generated if omitted)",
    )
    parser.add_argument(
        "--token",
        default=os.getenv("NEURALMESH_WORKER_TOKEN", ""),
        help="Shared worker authentication token (required in LAN mode)",
    )
    parser.add_argument(
        "--model-dir",
        default=os.getenv("NEURALMESH_MODEL_DIR", str(DEFAULT_MODEL_DIR)),
        help="Directory containing model_quantized.onnx, tokenizer.json, and config.json",
    )
    parser.add_argument(
        "--ort-threads",
        type=int,
        default=int(os.getenv("NEURALMESH_ORT_THREADS", "1")),
        help="ONNX Runtime intra-op CPU threads per worker (default: 1)",
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=1,
        help="Maximum in-flight tasks claimed per worker (default: 1)",
    )
    parser.add_argument(
        "--mode",
        choices=["local-multi-process", "lan-distributed"],
        default=None,
        help="Explicitly label worker deployment mode (auto-detected from coordinator URL if omitted)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    worker = NeuralMeshWorker(
        coordinator_url=args.coordinator,
        worker_id=args.worker_id,
        auth_token=args.token,
        model_dir=Path(args.model_dir),
        ort_threads=args.ort_threads,
        max_concurrency=args.max_concurrency,
        deployment_mode=args.mode,
    )

    def _handle_signal(_sig, _frame) -> None:
        logger.info("[%s] Shutdown signal received.", worker.worker_id)
        worker.stop("signal_shutdown")

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    try:
        return worker.run()
    finally:
        worker.stop("exit")


if __name__ == "__main__":
    raise SystemExit(main())
