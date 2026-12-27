"""Core coordinator engine for NeuralMesh distributed AI inference."""

from __future__ import annotations

import logging
import socket
import threading
import time
import uuid
from typing import Any, Callable, Optional

from backend.config import Settings
from backend.database import Database
from backend.models import (
    ScheduleAlgorithm,
    TaskResultRequest,
    WorkerHeartbeatRequest,
    WorkerRegisterRequest,
)
from backend.scheduler import TaskScheduler, compute_resource_score

logger = logging.getLogger("neuralmesh.coordinator")


def _detect_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


class Coordinator:
    """Manages workers, task queues, scheduling, leases, fault recovery, and events."""

    def __init__(
        self,
        settings: Settings,
        event_callback: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.settings = settings
        self.db = Database(settings.db_path)
        self.scheduler = TaskScheduler(default_algorithm=settings.default_algorithm)
        self._lock = threading.RLock()
        self._event_callback = event_callback
        self._started_at = time.time()
        self._stop_event = threading.Event()
        self._monitor_thread: Optional[threading.Thread] = None
        self._local_ip = _detect_local_ip()
        self._dirty = threading.Event()
        self._recover_previous_state()

    def _recover_previous_state(self) -> None:
        """Mark stale workers offline and requeue orphaned running tasks on startup."""
        now = time.time()
        workers = self.db.list_workers()
        stale_count = 0
        for w in workers:
            if w["status"] == "online":
                self.db.mark_worker_offline(w["worker_id"], now)
                stale_count += 1

        running_tasks = self.db.get_running_tasks()
        requeued = 0
        for t in running_tasks:
            outcome, _ = self.db.requeue_task(
                t["task_id"], "Coordinator restarted before task completion", now
            )
            if outcome in {"retrying", "failed"}:
                requeued += 1

        if stale_count or requeued:
            self._emit_event(
                "warning",
                "system",
                f"Recovered state on startup: marked {stale_count} stale worker(s) offline, requeued {requeued} task(s).",
            )
        else:
            self._emit_event(
                "info",
                "system",
                f"NeuralMesh coordinator initialized (mode={'LAN' if self.settings.lan_mode else 'local'}, algorithm={self.scheduler.algorithm}).",
            )

    def start_monitor(self) -> None:
        if self._monitor_thread and self._monitor_thread.is_alive():
            return
        self._stop_event.clear()
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            name="neuralmesh-monitor",
            daemon=True,
        )
        self._monitor_thread.start()

    def stop_monitor(self) -> None:
        self._stop_event.set()
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=3.0)

    def close(self) -> None:
        self.stop_monitor()
        self.db.close()

    def set_event_callback(self, callback: Callable[[dict[str, Any]], None]) -> None:
        self._event_callback = callback

    def consume_dirty(self) -> bool:
        if self._dirty.is_set():
            self._dirty.clear()
            return True
        return False

    def _mark_dirty(self) -> None:
        self._dirty.set()

    def _emit_event(
        self,
        level: str,
        category: str,
        message: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        event = self.db.add_event(level, category, message, metadata)
        self._mark_dirty()
        if self._event_callback:
            try:
                self._event_callback(event)
            except Exception:
                pass
        return event

    def _monitor_loop(self) -> None:
        while not self._stop_event.wait(self.settings.monitor_interval):
            try:
                self.check_health_and_leases()
            except Exception as exc:
                logger.exception("Monitor loop error: %s", exc)

    # ------------------------------------------------------------------
    # Worker lifecycle
    # ------------------------------------------------------------------

    def register_worker(self, req: WorkerRegisterRequest, remote_ip: str = "127.0.0.1") -> dict[str, Any]:
        now = time.time()
        with self._lock:
            worker_id = (req.worker_id or "").strip()
            if not worker_id:
                worker_id = f"node-{uuid.uuid4().hex[:8]}"

            existing = self.db.get_worker(worker_id)
            ip_address = req.ip_address or remote_ip or "127.0.0.1"
            deployment_mode = req.deployment_mode
            if deployment_mode not in {"local-multi-process", "lan-distributed"}:
                deployment_mode = (
                    "local-multi-process"
                    if ip_address in {"127.0.0.1", "::1", "localhost", self._local_ip}
                    else "lan-distributed"
                )

            data = {
                "worker_id": worker_id,
                "hostname": req.hostname,
                "ip_address": ip_address,
                "platform": req.platform,
                "status": "online",
                "logical_cores": req.logical_cores,
                "total_ram_gb": round(req.total_ram_gb, 2),
                "cpu_percent": round(req.cpu_percent, 1),
                "ram_percent": round(req.ram_percent, 1),
                "ram_available_gb": round(req.ram_available_gb, 2),
                "active_tasks": 0,
                "max_concurrency": req.max_concurrency,
                "completed_tasks": existing["completed_tasks"] if existing else 0,
                "failed_tasks": existing["failed_tasks"] if existing else 0,
                "total_latency_ms": existing["total_latency_ms"] if existing else 0.0,
                "model_name": req.model_name,
                "model_ready": int(req.model_ready),
                "deployment_mode": deployment_mode,
                "last_heartbeat": now,
                "connected_at": existing["connected_at"] if existing else now,
                "disconnected_at": None,
            }
            self.db.upsert_worker(data)

            # Requeue any old running tasks stuck to this worker ID before its reconnect
            orphaned = self.db.get_tasks_for_worker(worker_id, state="running")
            for t in orphaned:
                self.db.requeue_task(t["task_id"], f"Worker {worker_id} reconnected", now)

            action = "reconnected" if existing else "registered"
            self._emit_event(
                "info",
                "worker",
                f"Worker {worker_id} {action} ({req.hostname}, {req.logical_cores} cores, {req.total_ram_gb:.1f} GB RAM, {deployment_mode}).",
                {"worker_id": worker_id, "deployment_mode": deployment_mode, "ip_address": ip_address},
            )
            self._dispatch_pending_locked(now)
            return {
                "worker_id": worker_id,
                "heartbeat_interval": self.settings.heartbeat_interval,
                "task_lease_seconds": self.settings.task_lease_seconds,
                "algorithm": self.scheduler.algorithm,
                "deployment_mode": deployment_mode,
            }

    def record_heartbeat(self, req: WorkerHeartbeatRequest) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            existing = self.db.get_worker(req.worker_id)
            if not existing:
                return {"known": False, "status": "unknown_worker"}

            was_offline = existing["status"] != "online"
            self.db.update_worker_heartbeat(
                worker_id=req.worker_id,
                cpu_percent=round(req.cpu_percent, 1),
                ram_percent=round(req.ram_percent, 1),
                ram_available_gb=round(req.ram_available_gb, 2),
                active_tasks=req.active_tasks,
                model_ready=req.model_ready,
                timestamp=now,
            )
            if was_offline:
                self._emit_event(
                    "info",
                    "worker",
                    f"Worker {req.worker_id} returned online via heartbeat.",
                    {"worker_id": req.worker_id},
                )
            self._dispatch_pending_locked(now)
            self._mark_dirty()
            return {"known": True, "status": "ok", "algorithm": self.scheduler.algorithm}

    def disconnect_worker(self, worker_id: str, reason: str = "graceful_shutdown") -> dict[str, Any]:
        now = time.time()
        with self._lock:
            existing = self.db.get_worker(worker_id)
            if not existing:
                return {"found": False, "reassigned": 0}
            was_online = existing["status"] == "online"
            self.db.mark_worker_offline(worker_id, now)
            reassigned, failed = self._reassign_worker_tasks_locked(
                worker_id, f"Worker {worker_id} disconnected ({reason})", now
            )
            if was_online or reassigned or failed:
                self._emit_event(
                    "warning",
                    "fault_tolerance",
                    f"Worker {worker_id} disconnected ({reason}). Requeued {reassigned} task(s), failed {failed}.",
                    {"worker_id": worker_id, "reason": reason, "requeued": reassigned, "failed": failed},
                )
            self._dispatch_pending_locked(now)
            return {"found": True, "reassigned": reassigned, "failed": failed}

    def _reassign_worker_tasks_locked(self, worker_id: str, reason: str, now: float) -> tuple[int, int]:
        running = self.db.get_tasks_for_worker(worker_id, state="running")
        reassigned = 0
        failed = 0
        for task in running:
            outcome, _ = self.db.requeue_task(task["task_id"], reason, now)
            if outcome == "retrying":
                reassigned += 1
            elif outcome == "failed":
                failed += 1
        return reassigned, failed

    def check_health_and_leases(self) -> dict[str, int]:
        now = time.time()
        timed_out_workers = 0
        expired_tasks = 0
        reassigned_total = 0

        with self._lock:
            workers = self.db.list_workers()
            for w in workers:
                if w["status"] == "online":
                    silence = now - float(w["last_heartbeat"])
                    if silence > self.settings.heartbeat_timeout:
                        wid = w["worker_id"]
                        self.db.mark_worker_offline(wid, now)
                        timed_out_workers += 1
                        requeued, failed = self._reassign_worker_tasks_locked(
                            wid,
                            f"Heartbeat timeout after {silence:.1f}s on worker {wid}",
                            now,
                        )
                        reassigned_total += requeued
                        self._emit_event(
                            "error",
                            "fault_tolerance",
                            f"Heartbeat timeout detected for worker {wid} ({silence:.1f}s). Requeued {requeued} task(s), failed {failed}.",
                            {"worker_id": wid, "silence_seconds": round(silence, 1), "requeued": requeued, "failed": failed},
                        )

            running_tasks = self.db.get_running_tasks()
            for t in running_tasks:
                lease_exp = t.get("lease_expires_at")
                if lease_exp is not None and now > float(lease_exp):
                    wid = t.get("worker_id") or "unknown"
                    outcome, _ = self.db.requeue_task(
                        t["task_id"],
                        f"Task lease expired on worker {wid}",
                        now,
                    )
                    expired_tasks += 1
                    if outcome == "retrying":
                        reassigned_total += 1
                    self._emit_event(
                        "warning",
                        "fault_tolerance",
                        f"Lease expired for task {t['task_id']} on {wid} -> state={outcome}.",
                        {"task_id": t["task_id"], "worker_id": wid, "outcome": outcome},
                    )

            if timed_out_workers or expired_tasks:
                self._dispatch_pending_locked(now)

        return {
            "timed_out_workers": timed_out_workers,
            "expired_tasks": expired_tasks,
            "reassigned_tasks": reassigned_total,
        }

    # ------------------------------------------------------------------
    # Jobs, scheduling, task execution
    # ------------------------------------------------------------------

    def set_algorithm(self, algorithm: str) -> str:
        with self._lock:
            self.scheduler.set_algorithm(algorithm)
            self._emit_event(
                "info",
                "scheduler",
                f"Scheduling algorithm switched to '{algorithm}'.",
                {"algorithm": algorithm},
            )
            self._dispatch_pending_locked(time.time())
            return self.scheduler.algorithm

    def submit_job(
        self,
        texts: list[str],
        job_name: Optional[str] = None,
        algorithm: Optional[str] = None,
        source: str = "custom_text",
    ) -> dict[str, Any]:
        cleaned = [t.strip() for t in texts if t and t.strip()]
        if not cleaned:
            raise ValueError("Job must contain at least one non-empty text entry.")
        if len(cleaned) > self.settings.max_batch_texts:
            raise ValueError(
                f"Batch size {len(cleaned)} exceeds limit of {self.settings.max_batch_texts} texts."
            )

        now = time.time()
        with self._lock:
            algo = algorithm or self.scheduler.algorithm
            if algo not in {ScheduleAlgorithm.ROUND_ROBIN.value, ScheduleAlgorithm.RESOURCE_AWARE.value}:
                raise ValueError(f"Unsupported algorithm: {algo}")

            job_id = f"job-{uuid.uuid4().hex[:8]}"
            name = (job_name or f"Batch ({len(cleaned)} texts)").strip()[:128]
            job_row = {
                "job_id": job_id,
                "name": name,
                "source": source,
                "algorithm": algo,
                "status": "pending",
                "total_tasks": len(cleaned),
                "created_at": now,
                "started_at": None,
                "completed_at": None,
            }
            tasks = [
                {
                    "task_id": f"t-{uuid.uuid4().hex[:12]}",
                    "job_id": job_id,
                    "seq_index": idx,
                    "text": txt,
                    "state": "pending",
                    "worker_id": None,
                    "attempts": 0,
                    "max_retries": self.settings.max_retries,
                    "created_at": now,
                    "assigned_at": None,
                    "lease_expires_at": None,
                    "completed_at": None,
                }
                for idx, txt in enumerate(cleaned)
            ]
            self.db.create_job_and_tasks(job_row, tasks)
            self._emit_event(
                "info",
                "job",
                f"Submitted job {job_id} ('{name}'): {len(tasks)} task(s) using {algo} scheduler.",
                {"job_id": job_id, "task_count": len(tasks), "algorithm": algo, "source": source},
            )
            dispatched = self._dispatch_pending_locked(now)
            return {
                "job_id": job_id,
                "name": name,
                "algorithm": algo,
                "total_tasks": len(tasks),
                "dispatched_immediately": dispatched,
                "created_at": now,
            }

    def _dispatch_pending_locked(self, now: float) -> int:
        pending = self.db.get_pending_tasks(limit=200)
        if not pending:
            return 0
        workers = self.db.list_workers()
        online_workers = [w for w in workers if w["status"] == "online" and bool(w.get("model_ready", 1))]
        if not online_workers:
            return 0

        running_counts = self.db.count_running_by_worker()
        # Cache job algorithm lookups to honor per-job scheduling selection
        job_algos: dict[str, str] = {}
        dispatched = 0

        for task in pending:
            job_id = task["job_id"]
            if job_id not in job_algos:
                job = self.db.get_job(job_id)
                job_algos[job_id] = job["algorithm"] if job else self.scheduler.algorithm
            algo = job_algos[job_id]

            chosen = self.scheduler.select_worker(online_workers, running_counts, algorithm=algo)
            if chosen is None:
                break

            wid = chosen["worker_id"]
            lease_expires_at = now + self.settings.task_lease_seconds
            assigned = self.db.assign_task(task["task_id"], wid, now, lease_expires_at)
            if assigned:
                running_counts[wid] = running_counts.get(wid, 0) + 1
                dispatched += 1
                if task["state"] == "retrying":
                    self._emit_event(
                        "info",
                        "fault_tolerance",
                        f"Reassigned task {task['task_id']} (attempt {assigned['attempts']}) to worker {wid}.",
                        {"task_id": task["task_id"], "worker_id": wid, "attempt": assigned["attempts"]},
                    )

        if dispatched:
            self._mark_dirty()
        return dispatched

    def claim_tasks(self, worker_id: str, max_tasks: int = 1) -> list[dict[str, Any]]:
        now = time.time()
        with self._lock:
            worker = self.db.get_worker(worker_id)
            if not worker or worker["status"] != "online":
                return []

            # Ensure any newly eligible tasks are dispatched
            self._dispatch_pending_locked(now)

            assigned = self.db.get_tasks_for_worker(worker_id, state="running")
            selected = assigned[:max_tasks]
            return [
                {
                    "task_id": t["task_id"],
                    "job_id": t["job_id"],
                    "seq_index": t["seq_index"],
                    "text": t["text"],
                    "attempt": t["attempts"],
                    "lease_expires_at": t["lease_expires_at"],
                }
                for t in selected
            ]

    def submit_result(self, req: TaskResultRequest) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            outcome, task = self.db.record_task_result(
                task_id=req.task_id,
                worker_id=req.worker_id,
                attempt=req.attempt,
                success=req.success,
                label=req.label,
                confidence=req.confidence,
                scores=req.scores,
                execution_time_ms=req.execution_time_ms,
                error=req.error,
                completed_at=now,
            )

            if outcome == "duplicate":
                self._emit_event(
                    "warning",
                    "dedup",
                    f"Ignored duplicate result for task {req.task_id} from worker {req.worker_id}.",
                    {"task_id": req.task_id, "worker_id": req.worker_id},
                )
                return {"accepted": False, "outcome": "duplicate"}

            if outcome == "stale":
                return {"accepted": False, "outcome": "stale"}

            if outcome == "not_found":
                return {"accepted": False, "outcome": "not_found"}

            if outcome == "completed":
                self.db.increment_worker_stats(req.worker_id, completed=True, latency_ms=req.execution_time_ms)
                if task:
                    job = self.db.get_job(task["job_id"])
                    if job and job["status"] in {"completed", "completed_with_errors", "failed"}:
                        self._emit_event(
                            "info",
                            "job",
                            f"Job {job['job_id']} finished with status '{job['status']}'.",
                            {"job_id": job["job_id"], "status": job["status"]},
                        )
            elif outcome == "retrying":
                self.db.increment_worker_stats(req.worker_id, completed=False, latency_ms=0.0)
                self._emit_event(
                    "warning",
                    "task",
                    f"Task {req.task_id} failed on {req.worker_id}; queued for retry ({req.error}).",
                    {"task_id": req.task_id, "worker_id": req.worker_id},
                )
            elif outcome == "failed":
                self.db.increment_worker_stats(req.worker_id, completed=False, latency_ms=0.0)
                self._emit_event(
                    "error",
                    "task",
                    f"Task {req.task_id} permanently failed after {req.attempt} attempt(s): {req.error}",
                    {"task_id": req.task_id, "worker_id": req.worker_id},
                )

            self._dispatch_pending_locked(now)
            self._mark_dirty()
            return {"accepted": True, "outcome": outcome}

    # ------------------------------------------------------------------
    # Read API / Dashboard Snapshot
    # ------------------------------------------------------------------

    def list_workers_enriched(self) -> list[dict[str, Any]]:
        workers = self.db.list_workers()
        running_counts = self.db.count_running_by_worker()
        enriched: list[dict[str, Any]] = []
        for w in workers:
            wid = w["worker_id"]
            completed = int(w["completed_tasks"])
            avg_lat = (float(w["total_latency_ms"]) / completed) if completed > 0 else 0.0
            active = running_counts.get(wid, 0)
            score = compute_resource_score(w, active) if w["status"] == "online" else 0.0
            enriched.append(
                {
                    "worker_id": wid,
                    "hostname": w["hostname"],
                    "ip_address": w["ip_address"],
                    "platform": w["platform"],
                    "status": w["status"],
                    "logical_cores": int(w["logical_cores"]),
                    "total_ram_gb": float(w["total_ram_gb"]),
                    "cpu_percent": float(w["cpu_percent"]),
                    "ram_percent": float(w["ram_percent"]),
                    "ram_available_gb": float(w["ram_available_gb"]),
                    "active_tasks": active,
                    "max_concurrency": int(w["max_concurrency"]),
                    "completed_tasks": completed,
                    "failed_tasks": int(w["failed_tasks"]),
                    "avg_latency_ms": round(avg_lat, 2),
                    "model_name": w["model_name"],
                    "model_ready": bool(w["model_ready"]),
                    "deployment_mode": w["deployment_mode"],
                    "resource_score": score,
                    "last_heartbeat": float(w["last_heartbeat"]),
                    "connected_at": float(w["connected_at"]),
                    "disconnected_at": w["disconnected_at"],
                }
            )
        return enriched

    def get_snapshot(self) -> dict[str, Any]:
        workers = self.list_workers_enriched()
        online_workers = [w for w in workers if w["status"] == "online"]
        task_counts = self.db.get_global_task_counts()
        jobs = self.db.get_job_summaries(limit=20)
        events = self.db.get_events(limit=60)
        recent_results = self.db.get_recent_results(limit=60)
        benchmarks = self.db.list_benchmarks(limit=5)

        # Deduplicate workers sharing the same physical host so CPU cores, RAM,
        # and host utilization are never double-counted in local multi-process mode.
        hosts_map: dict[tuple[str, str], dict[str, Any]] = {}
        for w in online_workers:
            host_key = (
                str(w.get("hostname", "")).strip().lower(),
                str(w.get("ip_address", "")).strip().lower(),
            )
            prev = hosts_map.get(host_key)
            if prev is None or float(w["last_heartbeat"]) >= float(prev["last_heartbeat"]):
                hosts_map[host_key] = w
        unique_host_samples = list(hosts_map.values())
        unique_hosts = len(unique_host_samples)

        total_cores = sum(h["logical_cores"] for h in unique_host_samples)
        total_ram_gb = round(sum(h["total_ram_gb"] for h in unique_host_samples), 2)
        ram_available_gb = round(sum(h["ram_available_gb"] for h in unique_host_samples), 2)
        if unique_hosts == 1:
            avg_cpu = round(unique_host_samples[0]["cpu_percent"], 1)
            avg_ram = round(unique_host_samples[0]["ram_percent"], 1)
        elif unique_hosts > 1:
            avg_cpu = (
                round(
                    sum(h["cpu_percent"] * h["logical_cores"] for h in unique_host_samples) / total_cores,
                    1,
                )
                if total_cores > 0
                else 0.0
            )
            avg_ram = (
                round(
                    sum(h["ram_percent"] * h["total_ram_gb"] for h in unique_host_samples) / total_ram_gb,
                    1,
                )
                if total_ram_gb > 0
                else 0.0
            )
        else:
            avg_cpu = 0.0
            avg_ram = 0.0
        deployment_modes = sorted({w["deployment_mode"] for w in online_workers})

        return {
            "timestamp": time.time(),
            "uptime_seconds": round(time.time() - self._started_at, 1),
            "coordinator": {
                "host": self.settings.effective_host(),
                "port": self.settings.port,
                "lan_mode": self.settings.lan_mode,
                "auth_required": bool(self.settings.worker_token),
                "algorithm": self.scheduler.algorithm,
                "heartbeat_timeout": self.settings.heartbeat_timeout,
                "task_lease_seconds": self.settings.task_lease_seconds,
                "max_retries": self.settings.max_retries,
                "local_ip": self._local_ip,
                "deployment_modes": deployment_modes,
            },
            "summary": {
                "online_workers": len(online_workers),
                "total_workers": len(workers),
                "unique_hosts": unique_hosts,
                "shared_host": unique_hosts == 1 and len(online_workers) > 1,
                "total_cores": total_cores,
                "total_ram_gb": total_ram_gb,
                "ram_available_gb": ram_available_gb,
                "avg_cpu_percent": avg_cpu,
                "avg_ram_percent": avg_ram,
                "tasks": task_counts,
            },
            "workers": workers,
            "jobs": jobs,
            "recent_results": recent_results,
            "events": events,
            "benchmarks": benchmarks,
        }
