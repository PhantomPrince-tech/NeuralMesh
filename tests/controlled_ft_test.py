"""Controlled fault-tolerance verification script against a running NeuralMesh cluster.

Usage (requires a running cluster launched via `start.bat` / `scripts/start_cluster.py`):
    python tests/controlled_ft_test.py
    python tests/controlled_ft_test.py --coordinator http://127.0.0.1:8000 --worker-id local-node-2 --batch-size 240

Checks:
1. Identifies the running NeuralMesh worker processes from `.neuralmesh_pids.json`.
2. Submits a batch of real inference tasks within safe memory limits.
3. Terminates only the specified worker while it holds an unfinished assigned task.
4. Verifies heartbeat timeout detection.
5. Verifies automatic reassignment of unfinished tasks to remaining workers.
6. Verifies 100% completion with zero missing or duplicate results.
7. Records recovery time, task retries, worker distribution, and event logs.
8. Restarts the terminated worker using its original command and verifies reconnection.

Named without a `test_` prefix so `pytest` does not terminate a live cluster unexpectedly.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psutil

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PID_FILE = PROJECT_ROOT / ".neuralmesh_pids.json"
SAMPLE_CSV = PROJECT_ROOT / "sample_data" / "sentiment_samples.csv"
LOG_DIR = PROJECT_ROOT / "logs"


def iso(ts: float | None) -> str:
    if ts is None:
        return "N/A"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%H:%M:%S.%f")[:-3] + " UTC"


def load_texts(dataset_path: Path, total: int) -> list[str]:
    base: list[str] = []
    with dataset_path.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            t = (row.get("text") or "").strip()
            if t:
                base.append(t)
    if not base:
        raise RuntimeError(f"No text entries found in {dataset_path}")
    out: list[str] = []
    while len(out) < total:
        out.extend(base)
    return out[:total]


def run_controlled_test(
    base_url: str,
    target_worker: str,
    batch_size: int,
    dataset_path: Path,
    wait_timeout: float,
) -> int:
    if not PID_FILE.exists():
        print(
            f"[ERROR] {PID_FILE.name} not found. Start NeuralMesh first using `start.bat` "
            "or `python scripts/start_cluster.py`.",
            file=sys.stderr,
        )
        return 1

    print("=== STEP 1: IDENTIFY RUNNING NEURALMESH PROCESSES ===")
    pid_manifest = json.loads(PID_FILE.read_text(encoding="utf-8"))
    proc_info: dict[str, dict] = {}
    for entry in pid_manifest["processes"]:
        name = entry["name"]
        pid = int(entry["pid"])
        try:
            p = psutil.Process(pid)
            rss_mb = p.memory_info().rss / (1024 * 1024)
            cmdline = p.cmdline()
            status = p.status()
            proc_info[name] = {
                "pid": pid,
                "status": status,
                "rss_mb": round(rss_mb, 1),
                "cmdline": cmdline,
                "cwd": p.cwd(),
            }
            print(f"  {name:14s} | PID={pid:<6d} | status={status:8s} | RSS={rss_mb:6.1f} MB | cmd={' '.join(cmdline)}")
        except Exception as exc:
            print(f"  {name:14s} | PID={pid:<6d} | ERROR={exc}", file=sys.stderr)
            return 1

    if target_worker not in proc_info:
        print(f"[ERROR] Target worker '{target_worker}' not found in {PID_FILE.name}.", file=sys.stderr)
        return 1
    if "coordinator" not in proc_info:
        print(f"[ERROR] Coordinator entry not found in {PID_FILE.name}.", file=sys.stderr)
        return 1

    victim_pid = proc_info[target_worker]["pid"]
    victim_cmdline = list(proc_info[target_worker]["cmdline"])
    victim_cwd = proc_info[target_worker]["cwd"]
    coord_pid = proc_info["coordinator"]["pid"]
    survivors = {n: info["pid"] for n, info in proc_info.items() if n not in {"coordinator", target_worker}}

    with httpx.Client(base_url=base_url.rstrip("/"), timeout=10.0) as client:
        pre_health = client.get("/api/health").json()
        pre_state = client.get("/api/state").json()
        pre_event_max_id = max((e["id"] for e in pre_state.get("events", [])), default=0)
        pre_workers = {w["worker_id"]: w for w in pre_state.get("workers", [])}
        print(
            f"\nPre-test health: online={pre_health['online_workers']}/{pre_health['total_workers']}, "
            f"algo={pre_health['algorithm']}"
        )
        if target_worker in pre_workers:
            print(
                f"Pre-test RAM avail (host report): {pre_workers[target_worker]['ram_available_gb']} GB "
                f"({pre_workers[target_worker]['ram_percent']}% used)"
            )
        print(
            f"Heartbeat timeout: {pre_state['coordinator']['heartbeat_timeout']}s | "
            f"Lease: {pre_state['coordinator']['task_lease_seconds']}s | "
            f"Max retries: {pre_state['coordinator']['max_retries']}"
        )

        if pre_health["online_workers"] < 2:
            print(f"[ABORT] Need at least 2 online workers, got {pre_health['online_workers']}.", file=sys.stderr)
            return 1
        expected_online = pre_health["online_workers"]

        print(f"\n=== STEP 2: SUBMIT BATCH JOB ({batch_size} TEXTS) ===")
        texts = load_texts(dataset_path, batch_size)
        submit_ts = time.time()
        sub = client.post(
            "/api/jobs",
            json={
                "texts": texts,
                "job_name": f"Controlled Fault-Tolerance Test ({batch_size} tasks)",
                "source": "fault_tolerance_test",
            },
        )
        sub.raise_for_status()
        job_id = sub.json()["job_id"]
        print(f"  Submitted job_id={job_id} with {len(texts)} tasks at {iso(submit_ts)} (algo={sub.json()['algorithm']})")

        print(f"\n=== STEP 3: TERMINATE {target_worker} (PID {victim_pid}) WHILE HOLDING AN UNFINISHED TASK ===")
        interrupted_task = None
        kill_ts = None
        deadline = time.time() + 20.0
        while time.time() < deadline:
            detail = client.get(f"/api/jobs/{job_id}?limit={max(500, batch_size)}").json()
            running_on_victim = [
                t for t in detail["tasks"] if t["state"] == "running" and t["worker_id"] == target_worker
            ]
            if running_on_victim and (time.time() - submit_ts) >= 0.4:
                interrupted_task = running_on_victim[0]
                kill_ts = time.time()
                psutil.Process(victim_pid).kill()
                try:
                    psutil.Process(victim_pid).wait(timeout=3.0)
                except psutil.NoSuchProcess:
                    pass
                break
            time.sleep(0.02)

        if interrupted_task is None or kill_ts is None:
            print("[FAIL] Could not catch target worker holding an unfinished running task before job finished.")
            return 2

        print(f"  KILLED {target_worker} (PID {victim_pid}) at {iso(kill_ts)}")
        print(
            f"  Interrupted task: task_id={interrupted_task['task_id']}, "
            f"seq_index={interrupted_task['seq_index']}, attempt={interrupted_task['attempts']}"
        )

        print("\n=== STEP 4-6: MONITOR TIMEOUT DETECTION, REASSIGNMENT & COMPLETION ===")
        timeout_detected_ts = None
        reassigned_ts = None
        reassigned_to = None
        job_completed_ts = None
        final_detail = None

        monitor_deadline = time.time() + wait_timeout
        while time.time() < monitor_deadline:
            now = time.time()
            workers = {w["worker_id"]: w for w in client.get("/api/workers").json()["workers"]}
            detail = client.get(f"/api/jobs/{job_id}?limit={max(500, batch_size)}").json()
            job = detail["job"]

            if timeout_detected_ts is None and workers.get(target_worker, {}).get("status") == "offline":
                timeout_detected_ts = now
                print(
                    f"  [TIMEOUT DETECTED] {target_worker} marked OFFLINE at {iso(timeout_detected_ts)} "
                    f"(+{timeout_detected_ts - kill_ts:.3f}s after kill)"
                )

            target_row = next((t for t in detail["tasks"] if t["task_id"] == interrupted_task["task_id"]), None)
            if (
                target_row
                and reassigned_ts is None
                and target_row["attempts"] >= 2
                and target_row["worker_id"] not in (None, target_worker)
            ):
                reassigned_ts = now
                reassigned_to = target_row["worker_id"]
                print(
                    f"  [REASSIGNED] {interrupted_task['task_id']} reassigned to {reassigned_to} "
                    f"(attempt {target_row['attempts']}) at {iso(reassigned_ts)} (+{reassigned_ts - kill_ts:.3f}s after kill)"
                )

            if job["status"] in {"completed", "completed_with_errors", "failed"}:
                job_completed_ts = now
                final_detail = detail
                break
            time.sleep(0.15)

        if final_detail is None or job_completed_ts is None:
            print("[FAIL] Job did not finish before timeout.")
            return 3

        job = final_detail["job"]
        tasks = final_detail["tasks"]
        unique_ids = len({t["task_id"] for t in tasks})
        completed_ids = [t["task_id"] for t in tasks if t["state"] == "completed"]
        retried_tasks = [t for t in tasks if int(t.get("attempts", 0)) > 1]
        missing_seqs = sorted(set(range(len(texts))) - {t["seq_index"] for t in tasks if t["state"] == "completed"})

        coord_alive = psutil.pid_exists(coord_pid)
        survivors_alive = {n: psutil.pid_exists(pid) for n, pid in survivors.items()}
        victim_dead = not psutil.pid_exists(victim_pid)

        print("\n--- COMPLETION & INTEGRITY CHECKS ---")
        print(f"  Job status             : {job['status']}")
        print(f"  Completed / Total      : {job['completed_tasks']} / {job['total_tasks']}")
        print(f"  Failed tasks           : {job['failed_tasks']}")
        print(f"  Unique task_ids        : {unique_ids} (expected {len(texts)})")
        print(f"  Unique completed       : {len(set(completed_ids))} / {len(completed_ids)}")
        print(f"  Missing seq_indices    : {missing_seqs}")
        print(f"  Retried tasks (>1)     : {len(retried_tasks)}")
        for rt in retried_tasks:
            print(
                f"    - task_id={rt['task_id']} seq={rt['seq_index']} attempts={rt['attempts']} "
                f"final_worker={rt['worker_id']} state={rt['state']} label={rt['label']} conf={rt['confidence']}"
            )
        print(f"  Worker distribution    : {job['worker_distribution']}")
        print(f"  Elapsed (submit->done) : {job_completed_ts - submit_ts:.3f}s")
        if timeout_detected_ts:
            print(f"  Recovery (kill->timeout) : {timeout_detected_ts - kill_ts:.3f}s")
        if reassigned_ts:
            print(f"  Recovery (kill->reassign): {reassigned_ts - kill_ts:.3f}s")
        print(f"  Recovery (kill->done)    : {job_completed_ts - kill_ts:.3f}s")
        print(f"  Throughput / avg lat   : {job.get('throughput_tps')} tasks/s | {job.get('avg_latency_ms')} ms avg")
        print(f"  Coordinator alive      : {coord_alive} (PID {coord_pid})")
        print(f"  Survivors alive        : {survivors_alive}")
        print(f"  Victim PID dead        : {victim_dead} (PID {victim_pid})")

        print("\n=== STEP 7: SYSTEM EVENT LOGS DURING TEST ===")
        all_events = client.get("/api/events?limit=100").json()["events"]
        new_events = [e for e in reversed(all_events) if e["id"] > pre_event_max_id]
        for ev in new_events:
            print(f"  [{ev['id']}] {iso(ev['timestamp'])} [{ev['level'].upper():7s}] [{ev['category']}] {ev['message']}")

        print(f"\n=== STEP 8: RESTART {target_worker} AND VERIFY RECONNECTION ===")
        restart_ts = time.time()
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_path = LOG_DIR / f"{target_worker}.log"
        log_file = log_path.open("a", encoding="utf-8")
        log_file.write(f"\n--- Restarted by tests/controlled_ft_test.py at {iso(restart_ts)} ---\n")
        log_file.flush()

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONPATH"] = str(PROJECT_ROOT)
        popen_kwargs: dict = {
            "cwd": victim_cwd,
            "stdin": subprocess.DEVNULL,
            "stdout": log_file,
            "stderr": subprocess.STDOUT,
            "env": env,
            "close_fds": True,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                subprocess.DETACHED_PROCESS
                | subprocess.CREATE_NEW_PROCESS_GROUP
                | subprocess.CREATE_NO_WINDOW
            )
        else:
            popen_kwargs["start_new_session"] = True

        new_proc = subprocess.Popen(victim_cmdline, **popen_kwargs)
        print(f"  Launched restarted {target_worker} with NEW PID={new_proc.pid}")

        for entry in pid_manifest["processes"]:
            if entry["name"] == target_worker:
                entry["pid"] = new_proc.pid
        PID_FILE.write_text(json.dumps(pid_manifest, indent=2), encoding="utf-8")
        print(f"  Updated runtime {PID_FILE.name} with new worker PID for clean shutdown.")

        reconnect_ts = None
        rc_deadline = time.time() + 45.0
        while time.time() < rc_deadline:
            workers = {w["worker_id"]: w for w in client.get("/api/workers").json()["workers"]}
            w = workers.get(target_worker)
            if w and w["status"] == "online" and w["last_heartbeat"] > restart_ts:
                reconnect_ts = time.time()
                print(
                    f"  [RECONNECTED] {target_worker} online at {iso(reconnect_ts)} "
                    f"(+{reconnect_ts - restart_ts:.3f}s after restart), cpu={w['cpu_percent']}%, ram={w['ram_percent']}%"
                )
                break
            time.sleep(0.25)

        if reconnect_ts is None:
            print(f"[FAIL] {target_worker} did not reconnect within 45s.")
            return 4

        sanity = client.post(
            "/api/jobs",
            json={
                "texts": texts[:6],
                "job_name": "Post-Reconnect Sanity Check (6 tasks)",
                "algorithm": "round_robin",
                "source": "fault_tolerance_verify",
            },
        )
        sanity.raise_for_status()
        sanity_id = sanity.json()["job_id"]
        s_deadline = time.time() + 30.0
        s_job = None
        while time.time() < s_deadline:
            s_job = client.get(f"/api/jobs/{sanity_id}").json()["job"]
            if s_job["status"] in {"completed", "completed_with_errors", "failed"}:
                break
            time.sleep(0.15)
        print(
            f"  Post-reconnect sanity job ({sanity_id}): "
            f"status={s_job['status']}, {s_job['completed_tasks']}/{s_job['total_tasks']}, "
            f"dist={s_job['worker_distribution']}"
        )

        final_health = client.get("/api/health").json()
        print(f"  Final cluster health: status={final_health['status']}, online_workers={final_health['online_workers']}/{final_health['total_workers']}")

        all_passed = (
            job["status"] == "completed"
            and job["completed_tasks"] == len(texts)
            and job["failed_tasks"] == 0
            and unique_ids == len(texts)
            and len(set(completed_ids)) == len(texts)
            and not missing_seqs
            and timeout_detected_ts is not None
            and len(retried_tasks) >= 1
            and coord_alive
            and all(survivors_alive.values())
            and victim_dead
            and reconnect_ts is not None
            and final_health["online_workers"] == expected_online
            and s_job is not None
            and s_job["completed_tasks"] == 6
            and target_worker in s_job.get("worker_distribution", {})
        )
        print("\n=== OVERALL RESULT:", "PASS" if all_passed else "FAIL", "===")
        return 0 if all_passed else 5


def main() -> int:
    parser = argparse.ArgumentParser(description="Controlled live fault-tolerance test for NeuralMesh")
    parser.add_argument("--coordinator", default="http://127.0.0.1:8000", help="Running coordinator URL")
    parser.add_argument("--worker-id", default="local-node-2", help="Worker ID to terminate mid-batch")
    parser.add_argument("--batch-size", type=int, default=240, help="Number of inference tasks to submit")
    parser.add_argument("--dataset", default=str(SAMPLE_CSV), help="Path to CSV dataset")
    parser.add_argument("--timeout", type=float, default=90.0, help="Max seconds to wait for job completion")
    args = parser.parse_args()
    return run_controlled_test(
        base_url=args.coordinator,
        target_worker=args.worker_id,
        batch_size=args.batch_size,
        dataset_path=Path(args.dataset),
        wait_timeout=args.timeout,
    )


if __name__ == "__main__":
    raise SystemExit(main())
