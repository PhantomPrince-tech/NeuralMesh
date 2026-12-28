"""SQLite persistence layer for NeuralMesh."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional


class Database:
    """Thread-safe SQLite database wrapper using WAL mode for reliable persistence."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS workers (
                worker_id TEXT PRIMARY KEY,
                hostname TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                platform TEXT NOT NULL,
                status TEXT NOT NULL,
                logical_cores INTEGER NOT NULL,
                total_ram_gb REAL NOT NULL,
                cpu_percent REAL NOT NULL,
                ram_percent REAL NOT NULL,
                ram_available_gb REAL NOT NULL,
                active_tasks INTEGER NOT NULL DEFAULT 0,
                max_concurrency INTEGER NOT NULL DEFAULT 1,
                completed_tasks INTEGER NOT NULL DEFAULT 0,
                failed_tasks INTEGER NOT NULL DEFAULT 0,
                total_latency_ms REAL NOT NULL DEFAULT 0.0,
                model_name TEXT NOT NULL,
                model_ready INTEGER NOT NULL DEFAULT 1,
                deployment_mode TEXT NOT NULL DEFAULT 'local-multi-process',
                last_heartbeat REAL NOT NULL,
                connected_at REAL NOT NULL,
                disconnected_at REAL
            );

            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                source TEXT NOT NULL,
                algorithm TEXT NOT NULL,
                status TEXT NOT NULL,
                total_tasks INTEGER NOT NULL,
                created_at REAL NOT NULL,
                started_at REAL,
                completed_at REAL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                seq_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                state TEXT NOT NULL,
                worker_id TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                max_retries INTEGER NOT NULL DEFAULT 3,
                label TEXT,
                confidence REAL,
                scores_json TEXT,
                execution_time_ms REAL,
                error TEXT,
                created_at REAL NOT NULL,
                assigned_at REAL,
                lease_expires_at REAL,
                completed_at REAL,
                FOREIGN KEY (job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_tasks_job_id ON tasks(job_id);
            CREATE INDEX IF NOT EXISTS idx_tasks_state ON tasks(state);
            CREATE INDEX IF NOT EXISTS idx_tasks_worker_state ON tasks(worker_id, state);

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                level TEXT NOT NULL,
                category TEXT NOT NULL,
                message TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS benchmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at REAL NOT NULL,
                dataset_name TEXT NOT NULL,
                dataset_size INTEGER NOT NULL,
                model_name TEXT NOT NULL,
                environment_json TEXT NOT NULL,
                results_json TEXT NOT NULL
            );
            """
        )
        self._conn.commit()
        existing_cols = {
            row["name"] for row in self._conn.execute("PRAGMA table_info(workers)").fetchall()
        }
        for col, ddl in (
            ("process_pid", "INTEGER"),
            ("process_cpu_percent", "REAL"),
            ("process_ram_mb", "REAL"),
        ):
            if col not in existing_cols:
                self._conn.execute(f"ALTER TABLE workers ADD COLUMN {col} {ddl}")
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def upsert_worker(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO workers (
                    worker_id, hostname, ip_address, platform, status,
                    logical_cores, total_ram_gb, cpu_percent, ram_percent, ram_available_gb,
                    process_pid, process_cpu_percent, process_ram_mb,
                    active_tasks, max_concurrency, completed_tasks, failed_tasks, total_latency_ms,
                    model_name, model_ready, deployment_mode, last_heartbeat, connected_at, disconnected_at
                ) VALUES (
                    :worker_id, :hostname, :ip_address, :platform, :status,
                    :logical_cores, :total_ram_gb, :cpu_percent, :ram_percent, :ram_available_gb,
                    :process_pid, :process_cpu_percent, :process_ram_mb,
                    :active_tasks, :max_concurrency, :completed_tasks, :failed_tasks, :total_latency_ms,
                    :model_name, :model_ready, :deployment_mode, :last_heartbeat, :connected_at, :disconnected_at
                )
                ON CONFLICT(worker_id) DO UPDATE SET
                    hostname = excluded.hostname,
                    ip_address = excluded.ip_address,
                    platform = excluded.platform,
                    status = excluded.status,
                    logical_cores = excluded.logical_cores,
                    total_ram_gb = excluded.total_ram_gb,
                    cpu_percent = excluded.cpu_percent,
                    ram_percent = excluded.ram_percent,
                    ram_available_gb = excluded.ram_available_gb,
                    process_pid = excluded.process_pid,
                    process_cpu_percent = excluded.process_cpu_percent,
                    process_ram_mb = excluded.process_ram_mb,
                    active_tasks = excluded.active_tasks,
                    max_concurrency = excluded.max_concurrency,
                    model_name = excluded.model_name,
                    model_ready = excluded.model_ready,
                    deployment_mode = excluded.deployment_mode,
                    last_heartbeat = excluded.last_heartbeat,
                    disconnected_at = excluded.disconnected_at
                """,
                data,
            )
            self._conn.commit()

    def update_worker_heartbeat(
        self,
        worker_id: str,
        cpu_percent: float,
        ram_percent: float,
        ram_available_gb: float,
        active_tasks: int,
        model_ready: bool,
        timestamp: float,
        process_cpu_percent: Optional[float] = None,
        process_ram_mb: Optional[float] = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE workers
                SET status = 'online',
                    cpu_percent = ?,
                    ram_percent = ?,
                    ram_available_gb = ?,
                    process_cpu_percent = COALESCE(?, process_cpu_percent),
                    process_ram_mb = COALESCE(?, process_ram_mb),
                    active_tasks = ?,
                    model_ready = ?,
                    last_heartbeat = ?,
                    disconnected_at = NULL
                WHERE worker_id = ?
                """,
                (
                    cpu_percent,
                    ram_percent,
                    ram_available_gb,
                    process_cpu_percent,
                    process_ram_mb,
                    active_tasks,
                    int(model_ready),
                    timestamp,
                    worker_id,
                ),
            )
            self._conn.commit()

    def mark_worker_offline(self, worker_id: str, timestamp: float) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE workers
                SET status = 'offline',
                    active_tasks = 0,
                    disconnected_at = ?
                WHERE worker_id = ?
                """,
                (timestamp, worker_id),
            )
            self._conn.commit()

    def increment_worker_stats(self, worker_id: str, completed: bool, latency_ms: float) -> None:
        with self._lock:
            if completed:
                self._conn.execute(
                    """
                    UPDATE workers
                    SET completed_tasks = completed_tasks + 1,
                        total_latency_ms = total_latency_ms + ?
                    WHERE worker_id = ?
                    """,
                    (latency_ms, worker_id),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE workers
                    SET failed_tasks = failed_tasks + 1
                    WHERE worker_id = ?
                    """,
                    (worker_id,),
                )
            self._conn.commit()

    def list_workers(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM workers ORDER BY connected_at ASC").fetchall()
            return [dict(row) for row in rows]

    def get_worker(self, worker_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM workers WHERE worker_id = ?", (worker_id,)).fetchone()
            return dict(row) if row else None

    def create_job_and_tasks(
        self,
        job: dict[str, Any],
        tasks: list[dict[str, Any]],
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (job_id, name, source, algorithm, status, total_tasks, created_at, started_at, completed_at)
                VALUES (:job_id, :name, :source, :algorithm, :status, :total_tasks, :created_at, :started_at, :completed_at)
                """,
                job,
            )
            self._conn.executemany(
                """
                INSERT INTO tasks (
                    task_id, job_id, seq_index, text, state, worker_id, attempts, max_retries,
                    created_at, assigned_at, lease_expires_at, completed_at
                ) VALUES (
                    :task_id, :job_id, :seq_index, :text, :state, :worker_id, :attempts, :max_retries,
                    :created_at, :assigned_at, :lease_expires_at, :completed_at
                )
                """,
                tasks,
            )
            self._conn.commit()

    def assign_task(
        self,
        task_id: str,
        worker_id: str,
        assigned_at: float,
        lease_expires_at: float,
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE tasks
                SET state = 'running',
                    worker_id = ?,
                    attempts = attempts + 1,
                    assigned_at = ?,
                    lease_expires_at = ?,
                    error = NULL
                WHERE task_id = ?
                  AND state IN ('pending', 'retrying')
                """,
                (worker_id, assigned_at, lease_expires_at, task_id),
            )
            if cur.rowcount == 0:
                return None
            row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if row:
                self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'running',
                        started_at = COALESCE(started_at, ?)
                    WHERE job_id = ? AND status = 'pending'
                    """,
                    (assigned_at, row["job_id"]),
                )
            self._conn.commit()
            return dict(row) if row else None

    def record_task_result(
        self,
        task_id: str,
        worker_id: str,
        attempt: int,
        success: bool,
        label: Optional[str],
        confidence: Optional[float],
        scores: Optional[dict[str, float]],
        execution_time_ms: float,
        error: Optional[str],
        completed_at: float,
    ) -> tuple[str, Optional[dict[str, Any]]]:
        """Atomically record task completion and prevent duplicate results.

        Returns (outcome, task_row) where outcome is one of:
        'completed', 'retrying', 'failed', 'duplicate', 'stale', 'not_found'.
        """
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if not row:
                return "not_found", None
            if row["state"] == "completed":
                return "duplicate", dict(row)
            if row["state"] == "failed":
                return "duplicate", dict(row)
            if row["state"] != "running" or row["worker_id"] != worker_id or row["attempts"] != attempt:
                return "stale", dict(row)

            if success:
                self._conn.execute(
                    """
                    UPDATE tasks
                    SET state = 'completed',
                        label = ?,
                        confidence = ?,
                        scores_json = ?,
                        execution_time_ms = ?,
                        error = NULL,
                        lease_expires_at = NULL,
                        completed_at = ?
                    WHERE task_id = ? AND state = 'running' AND attempts = ?
                    """,
                    (
                        label,
                        confidence,
                        json.dumps(scores) if scores is not None else None,
                        execution_time_ms,
                        completed_at,
                        task_id,
                        attempt,
                    ),
                )
                outcome = "completed"
            elif row["attempts"] < row["max_retries"]:
                self._conn.execute(
                    """
                    UPDATE tasks
                    SET state = 'retrying',
                        worker_id = NULL,
                        error = ?,
                        lease_expires_at = NULL
                    WHERE task_id = ? AND state = 'running' AND attempts = ?
                    """,
                    (error or "Worker reported failure", task_id, attempt),
                )
                outcome = "retrying"
            else:
                self._conn.execute(
                    """
                    UPDATE tasks
                    SET state = 'failed',
                        error = ?,
                        execution_time_ms = ?,
                        lease_expires_at = NULL,
                        completed_at = ?
                    WHERE task_id = ? AND state = 'running' AND attempts = ?
                    """,
                    (error or "Exceeded maximum retries", execution_time_ms, completed_at, task_id, attempt),
                )
                outcome = "failed"

            updated = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if updated:
                self._refresh_job_status_locked(updated["job_id"], completed_at)
            self._conn.commit()
            return outcome, dict(updated) if updated else None

    def requeue_task(self, task_id: str, reason: str, now: float) -> tuple[str, Optional[dict[str, Any]]]:
        """Requeue a running task after worker disconnect or lease timeout."""
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if not row or row["state"] != "running":
                return "ignored", None
            if row["attempts"] < row["max_retries"]:
                self._conn.execute(
                    """
                    UPDATE tasks
                    SET state = 'retrying',
                        worker_id = NULL,
                        error = ?,
                        lease_expires_at = NULL
                    WHERE task_id = ? AND state = 'running'
                    """,
                    (reason, task_id),
                )
                outcome = "retrying"
            else:
                self._conn.execute(
                    """
                    UPDATE tasks
                    SET state = 'failed',
                        worker_id = NULL,
                        error = ?,
                        lease_expires_at = NULL,
                        completed_at = ?
                    WHERE task_id = ? AND state = 'running'
                    """,
                    (f"{reason} (max retries exceeded)", now, task_id),
                )
                outcome = "failed"
            updated = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            if updated:
                self._refresh_job_status_locked(updated["job_id"], now)
            self._conn.commit()
            return outcome, dict(updated) if updated else None

    def _refresh_job_status_locked(self, job_id: str, now: float) -> None:
        counts = self._conn.execute(
            """
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN state = 'completed' THEN 1 ELSE 0 END) as completed,
                SUM(CASE WHEN state = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN state IN ('pending', 'running', 'retrying') THEN 1 ELSE 0 END) as active
            FROM tasks WHERE job_id = ?
            """,
            (job_id,),
        ).fetchone()
        if not counts or counts["total"] == 0:
            return
        if counts["active"] == 0:
            if counts["failed"] == 0:
                status = "completed"
            elif counts["completed"] > 0:
                status = "completed_with_errors"
            else:
                status = "failed"
            self._conn.execute(
                "UPDATE jobs SET status = ?, completed_at = COALESCE(completed_at, ?) WHERE job_id = ?",
                (status, now, job_id),
            )
        else:
            self._conn.execute(
                "UPDATE jobs SET status = 'running', completed_at = NULL WHERE job_id = ?",
                (job_id,),
            )

    def get_pending_tasks(self, limit: int = 500) -> list[dict[str, Any]]:
        with self._lock:
            # Prioritize retrying tasks slightly ahead of untouched pending tasks
            rows = self._conn.execute(
                """
                SELECT * FROM tasks
                WHERE state IN ('retrying', 'pending')
                ORDER BY CASE WHEN state = 'retrying' THEN 0 ELSE 1 END, created_at ASC, seq_index ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_running_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM tasks WHERE state = 'running'").fetchall()
            return [dict(r) for r in rows]

    def get_tasks_for_worker(self, worker_id: str, state: str = "running") -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tasks WHERE worker_id = ? AND state = ? ORDER BY assigned_at ASC, seq_index ASC",
                (worker_id, state),
            ).fetchall()
            return [dict(r) for r in rows]

    def count_running_by_worker(self) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT worker_id, COUNT(*) as cnt FROM tasks WHERE state = 'running' AND worker_id IS NOT NULL GROUP BY worker_id"
            ).fetchall()
            return {row["worker_id"]: int(row["cnt"]) for row in rows}

    def get_global_task_counts(self) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT state, COUNT(*) as cnt FROM tasks GROUP BY state"
            ).fetchall()
            counts = {"pending": 0, "running": 0, "retrying": 0, "completed": 0, "failed": 0, "total": 0}
            for row in rows:
                state = row["state"]
                cnt = int(row["cnt"])
                if state in counts:
                    counts[state] = cnt
                counts["total"] += cnt
            return counts

    def get_job_summaries(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            jobs = self._conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            summaries: list[dict[str, Any]] = []
            for job in jobs:
                job_id = job["job_id"]
                rows = self._conn.execute(
                    "SELECT state, worker_id, execution_time_ms, attempts FROM tasks WHERE job_id = ?",
                    (job_id,),
                ).fetchall()
                counts = {"pending": 0, "running": 0, "retrying": 0, "completed": 0, "failed": 0}
                dist: dict[str, int] = {}
                latencies: list[float] = []
                retry_count = 0
                for r in rows:
                    s = r["state"]
                    if s in counts:
                        counts[s] += 1
                    if int(r["attempts"] or 0) > 1:
                        retry_count += int(r["attempts"]) - 1
                    if r["worker_id"] and s == "completed":
                        dist[r["worker_id"]] = dist.get(r["worker_id"], 0) + 1
                    if s == "completed" and r["execution_time_ms"] is not None:
                        latencies.append(float(r["execution_time_ms"]))

                elapsed: Optional[float] = None
                throughput: Optional[float] = None
                start = job["started_at"] or job["created_at"]
                if job["completed_at"] and start:
                    elapsed = max(0.001, float(job["completed_at"]) - float(start))
                    throughput = counts["completed"] / elapsed
                elif start and (counts["completed"] > 0 or counts["running"] > 0):
                    elapsed = max(0.001, time.time() - float(start))
                    if counts["completed"] > 0:
                        throughput = counts["completed"] / elapsed

                avg_latency = (sum(latencies) / len(latencies)) if latencies else None
                p95_latency: Optional[float] = None
                if latencies:
                    sorted_lat = sorted(latencies)
                    idx = min(len(sorted_lat) - 1, int(round(0.95 * (len(sorted_lat) - 1))))
                    p95_latency = sorted_lat[idx]
                summaries.append(
                    {
                        "job_id": job_id,
                        "name": job["name"],
                        "source": job["source"],
                        "algorithm": job["algorithm"],
                        "status": job["status"],
                        "total_tasks": int(job["total_tasks"]),
                        "pending_tasks": counts["pending"],
                        "running_tasks": counts["running"],
                        "retrying_tasks": counts["retrying"],
                        "completed_tasks": counts["completed"],
                        "failed_tasks": counts["failed"],
                        "retry_count": retry_count,
                        "created_at": job["created_at"],
                        "started_at": job["started_at"],
                        "completed_at": job["completed_at"],
                        "elapsed_seconds": round(elapsed, 3) if elapsed is not None else None,
                        "throughput_tps": round(throughput, 2) if throughput is not None else None,
                        "avg_latency_ms": round(avg_latency, 2) if avg_latency is not None else None,
                        "p95_latency_ms": round(p95_latency, 2) if p95_latency is not None else None,
                        "worker_distribution": dist,
                    }
                )
            return summaries

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    def get_job_tasks(self, job_id: str, limit: int = 5000, offset: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM tasks
                WHERE job_id = ?
                ORDER BY seq_index ASC
                LIMIT ? OFFSET ?
                """,
                (job_id, limit, offset),
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                if d.get("scores_json"):
                    try:
                        d["scores"] = json.loads(d["scores_json"])
                    except Exception:
                        d["scores"] = None
                else:
                    d["scores"] = None
                d.pop("scores_json", None)
                result.append(d)
            return result

    def get_recent_results(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT t.*, j.name as job_name, j.algorithm as job_algorithm
                FROM tasks t
                JOIN jobs j ON j.job_id = t.job_id
                WHERE t.state IN ('completed', 'failed', 'running', 'retrying')
                ORDER BY COALESCE(t.completed_at, t.assigned_at, t.created_at) DESC, t.seq_index ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                if d.get("scores_json"):
                    try:
                        d["scores"] = json.loads(d["scores_json"])
                    except Exception:
                        d["scores"] = None
                else:
                    d["scores"] = None
                d.pop("scores_json", None)
                result.append(d)
            return result

    def add_event(self, level: str, category: str, message: str, metadata: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        ts = time.time()
        meta = metadata or {}
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO events (timestamp, level, category, message, metadata_json) VALUES (?, ?, ?, ?, ?)",
                (ts, level, category, message, json.dumps(meta)),
            )
            self._conn.commit()
            return {
                "id": int(cur.lastrowid),
                "timestamp": ts,
                "level": level,
                "category": category,
                "message": message,
                "metadata": meta,
            }

    def get_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            events = []
            for r in rows:
                try:
                    meta = json.loads(r["metadata_json"])
                except Exception:
                    meta = {}
                events.append(
                    {
                        "id": int(r["id"]),
                        "timestamp": r["timestamp"],
                        "level": r["level"],
                        "category": r["category"],
                        "message": r["message"],
                        "metadata": meta,
                    }
                )
            return events

    def save_benchmark(
        self,
        dataset_name: str,
        dataset_size: int,
        model_name: str,
        environment: dict[str, Any],
        results: list[dict[str, Any]],
    ) -> dict[str, Any]:
        ts = time.time()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO benchmarks (created_at, dataset_name, dataset_size, model_name, environment_json, results_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ts, dataset_name, dataset_size, model_name, json.dumps(environment), json.dumps(results)),
            )
            self._conn.commit()
            return {
                "id": int(cur.lastrowid),
                "created_at": ts,
                "dataset_name": dataset_name,
                "dataset_size": dataset_size,
                "model_name": model_name,
                "environment": environment,
                "results": results,
            }

    def list_benchmarks(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM benchmarks ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            items = []
            for r in rows:
                items.append(
                    {
                        "id": int(r["id"]),
                        "created_at": r["created_at"],
                        "dataset_name": r["dataset_name"],
                        "dataset_size": int(r["dataset_size"]),
                        "model_name": r["model_name"],
                        "environment": json.loads(r["environment_json"]),
                        "results": json.loads(r["results_json"]),
                    }
                )
            return items
