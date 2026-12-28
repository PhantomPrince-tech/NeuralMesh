"""End-to-end distributed test with real worker subprocesses and mid-batch fault recovery."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from backend.config import Settings
from backend.main import create_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_e2e_distributed_inference_and_failover(tmp_path: Path) -> None:
    port = 8195
    base_url = f"http://127.0.0.1:{port}"
    model_dir = PROJECT_ROOT / "models"
    assert (model_dir / "model_quantized.onnx").exists(), "Model must be downloaded before running e2e test."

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
        db_path=tmp_path / "e2e.db",
        model_dir=model_dir,
    )
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    procs: dict[str, subprocess.Popen] = {}
    try:
        with httpx.Client(base_url=base_url, timeout=10.0) as client:
            deadline = time.time() + 15.0
            while time.time() < deadline:
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except Exception:
                    pass
                time.sleep(0.1)

            for wid in ("e2e-w1", "e2e-w2", "e2e-w3"):
                procs[wid] = subprocess.Popen(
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
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    cwd=str(PROJECT_ROOT),
                )

            # Wait for all 3 workers
            deadline = time.time() + 60.0
            while time.time() < deadline:
                health = client.get("/api/health").json()
                if health["online_workers"] == 3:
                    break
                time.sleep(0.25)
            assert client.get("/api/health").json()["online_workers"] == 3

            # Submit real mixed sentiment batch (30 entries)
            texts = [
                "The distributed cluster performed smoothly and exceeded expectations." if i % 2 == 0
                else "The server crashed horribly and delivered completely broken output."
                for i in range(30)
            ]
            sub = client.post(
                "/api/jobs",
                json={"texts": texts, "job_name": "E2E Failover Batch", "algorithm": "round_robin"},
            )
            assert sub.status_code == 200
            job_id = sub.json()["job_id"]

            # Kill e2e-w2 mid-batch
            time.sleep(0.35)
            procs["e2e-w2"].kill()
            procs["e2e-w2"].wait(timeout=5)

            # Wait for completion
            deadline = time.time() + 120.0
            while time.time() < deadline:
                job = client.get(f"/api/jobs/{job_id}").json()["job"]
                if job["status"] in {"completed", "completed_with_errors", "failed"}:
                    break
                time.sleep(0.25)

            detail = client.get(f"/api/jobs/{job_id}").json()
            job = detail["job"]
            tasks = detail["tasks"]

            assert job["status"] == "completed"
            assert job["completed_tasks"] == 30
            assert job["failed_tasks"] == 0
            assert len({t["task_id"] for t in tasks}) == 30

            # Verify real sentiment accuracy on clear inputs
            correct = sum(
                1 for t in tasks
                if (t["seq_index"] % 2 == 0 and t["label"] == "POSITIVE")
                or (t["seq_index"] % 2 == 1 and t["label"] == "NEGATIVE")
            )
            assert correct >= 28

            # Verify CSV export
            csv_resp = client.get(f"/api/jobs/{job_id}/export")
            assert csv_resp.status_code == 200
            assert len(csv_resp.text.strip().splitlines()) == 31
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.terminate()
        for p in procs.values():
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        server.should_exit = True
        thread.join(timeout=5)
