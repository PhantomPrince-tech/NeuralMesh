"""Reproducible fault-tolerance demonstration for NeuralMesh.

Demonstrates:
1. Three independent worker processes connect to a coordinator.
2. A batch sentiment inference job starts.
3. One worker is abruptly terminated (simulating crash / power loss) mid-batch.
4. The coordinator detects the dead worker via heartbeat timeout.
5. Unfinished tasks are automatically reassigned to surviving workers.
6. The job reaches 100% completion with zero duplicate results.
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Settings
from backend.main import create_app


def load_sample_texts(limit: int = 80) -> list[str]:
    sample = PROJECT_ROOT / "sample_data" / "sentiment_samples.csv"
    texts: list[str] = []
    with sample.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            t = (row.get("text") or "").strip()
            if t:
                texts.append(t)
            if len(texts) >= limit:
                break
    return texts


def run_demo(
    coordinator_url: str | None = None,
    port: int = 8150,
    batch_size: int = 80,
) -> int:
    model_dir = PROJECT_ROOT / "models"
    if not (model_dir / "model_quantized.onnx").exists():
        print("[ERROR] Model not cached. Run `python scripts/download_model.py` first.", file=sys.stderr)
        return 1

    texts = load_sample_texts(batch_size)
    server = None
    server_thread = None
    tmp_dir_obj = None

    if coordinator_url:
        base_url = coordinator_url.rstrip("/")
        print(f"Using running coordinator at {base_url}")
    else:
        tmp_dir_obj = tempfile.TemporaryDirectory(prefix="nm_ft_")
        db_path = Path(tmp_dir_obj.name) / "ft_demo.db"
        cfg = Settings(
            host="127.0.0.1",
            port=port,
            lan_mode=False,
            worker_token="",
            default_algorithm="round_robin",
            heartbeat_interval=1.0,
            heartbeat_timeout=3.0,
            task_lease_seconds=6.0,
            max_retries=3,
            monitor_interval=0.5,
            db_path=db_path,
            model_dir=model_dir,
        )
        app = create_app(cfg)
        uv_cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        server = uvicorn.Server(uv_cfg)
        server_thread = threading.Thread(target=server.run, daemon=True)
        server_thread.start()
        base_url = f"http://127.0.0.1:{port}"

        deadline = time.time() + 15.0
        with httpx.Client(base_url=base_url, timeout=2.0) as client:
            while time.time() < deadline:
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except Exception:
                    pass
                time.sleep(0.1)
        print(f"[1/6] Started isolated coordinator at {base_url} (heartbeat_timeout=3.0s)")

    procs: dict[str, subprocess.Popen] = {}
    try:
        worker_ids = ["ft-worker-1", "ft-worker-2", "ft-worker-3"]
        for wid in worker_ids:
            p = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "worker.worker",
                    "--coordinator",
                    base_url,
                    "--worker-id",
                    wid,
                    "--model-dir",
                    str(model_dir),
                    "--ort-threads",
                    "1",
                    "--mode",
                    "local-multi-process",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=str(PROJECT_ROOT),
            )
            procs[wid] = p

        with httpx.Client(base_url=base_url, timeout=10.0) as client:
            deadline = time.time() + 60.0
            while time.time() < deadline:
                workers = client.get("/api/workers").json()["workers"]
                online = {w["worker_id"] for w in workers if w["status"] == "online"}
                if all(wid in online for wid in worker_ids):
                    break
                time.sleep(0.25)
            else:
                raise TimeoutError("Not all fault-tolerance demo workers registered in time.")
            print(f"[2/6] Connected 3 independent workers: {', '.join(worker_ids)}")

            # Start batch job
            sub = client.post(
                "/api/jobs",
                json={
                    "texts": texts,
                    "job_name": f"Fault Tolerance Demo ({len(texts)} texts)",
                    "algorithm": "round_robin",
                    "source": "fault_tolerance_demo",
                },
            )
            sub.raise_for_status()
            job_id = sub.json()["job_id"]
            print(f"[3/6] Started batch job {job_id} with {len(texts)} real inference tasks.")

            # Wait briefly until tasks are actively executing, then kill worker-2 abruptly!
            time.sleep(0.6)
            victim_id = "ft-worker-2"
            victim_proc = procs[victim_id]
            victim_proc.kill()
            victim_proc.wait(timeout=5)
            print(f"[4/6] Abruptly killed {victim_id} (PID {victim_proc.pid}) mid-batch!")

            # Wait for coordinator to mark worker offline and complete the job
            deadline = time.time() + 180.0
            detected_offline = False
            while time.time() < deadline:
                state = client.get(f"/api/jobs/{job_id}").json()
                job = state["job"]
                workers = client.get("/api/workers").json()["workers"]
                victim_state = next((w["status"] for w in workers if w["worker_id"] == victim_id), "unknown")
                if victim_state == "offline" and not detected_offline:
                    detected_offline = True
                    print(f"[5/6] Coordinator detected {victim_id} OFFLINE and reassigned unfinished tasks.")
                if job["status"] in {"completed", "completed_with_errors", "failed"}:
                    break
                time.sleep(0.25)
            else:
                raise TimeoutError("Fault tolerance demo job did not finish before timeout.")

            tasks = state["tasks"]
            task_ids = [t["task_id"] for t in tasks]
            unique_ids = len(set(task_ids))
            completed = job["completed_tasks"]
            failed = job["failed_tasks"]
            print(
                f"[6/6] Job {job_id} finished: status={job['status']}, completed={completed}/{len(texts)}, "
                f"failed={failed}, unique_task_ids={unique_ids}"
            )
            print(f"      Worker completion distribution: {job['worker_distribution']}")

            # Print real fault-tolerance events logged by coordinator
            events = client.get("/api/events?limit=25").json()["events"]
            ft_events = [e for e in reversed(events) if e["category"] == "fault_tolerance"]
            if ft_events:
                print("\nRecorded fault-tolerance events:")
                for ev in ft_events:
                    print(f"  - [{ev['level'].upper()}] {ev['message']}")

            ok = completed == len(texts) and failed == 0 and detected_offline and unique_ids == len(texts)
            print("\n[PASS] Fault tolerance verified." if ok else "\n[FAIL] Fault tolerance verification did not meet all criteria.")
            return 0 if ok else 1
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.terminate()
        for p in procs.values():
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                p.kill()
        if server:
            server.should_exit = True
        if server_thread:
            server_thread.join(timeout=5)
        if tmp_dir_obj:
            tmp_dir_obj.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run reproducible NeuralMesh fault tolerance demonstration")
    parser.add_argument("--coordinator", default=None, help="Optional running coordinator URL (e.g. http://127.0.0.1:8000)")
    parser.add_argument("--batch-size", type=int, default=80, help="Number of texts in the demo batch")
    args = parser.parse_args()
    return run_demo(coordinator_url=args.coordinator, batch_size=args.batch_size)


if __name__ == "__main__":
    raise SystemExit(main())
