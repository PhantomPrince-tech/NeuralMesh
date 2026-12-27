"""Reproducible benchmark suite for NeuralMesh.

Compares:
1. Single-worker Round-Robin
2. Single-worker Resource-Aware
3. Multi-worker (N=3) Round-Robin
4. Multi-worker (N=3) Resource-Aware

Uses the exact same dataset (sample_data/sentiment_samples.csv) and cached ONNX model.
Warms up every worker before measuring and documents honestly whether workers share
the same physical CPU. Never fabricates or adjusts numbers.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Optional

import httpx
import psutil
import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Settings
from backend.main import create_app
from worker.inference import DEFAULT_MODEL_NAME

SAMPLE_CSV = PROJECT_ROOT / "sample_data" / "sentiment_samples.csv"
RESULTS_DIR = PROJECT_ROOT / "benchmarks" / "results"


def load_texts(dataset_path: Path, limit: int) -> list[str]:
    texts: list[str] = []
    with dataset_path.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            txt = (row.get("text") or "").strip()
            if txt:
                texts.append(txt)
            if len(texts) >= limit:
                break
    if not texts:
        raise RuntimeError(f"No texts found in {dataset_path}")
    return texts


def wait_for_workers(base_url: str, expected: int, timeout: float = 45.0) -> None:
    deadline = time.time() + timeout
    with httpx.Client(base_url=base_url, timeout=5.0) as client:
        while time.time() < deadline:
            try:
                r = client.get("/api/health")
                if r.status_code == 200 and r.json().get("online_workers", 0) >= expected:
                    return
            except Exception:
                pass
            time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for {expected} worker(s) to register.")


def wait_for_job(base_url: str, job_id: str, timeout: float = 240.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        while time.time() < deadline:
            r = client.get(f"/api/jobs/{job_id}")
            r.raise_for_status()
            job = r.json()["job"]
            if job["status"] in {"completed", "completed_with_errors", "failed"}:
                return job
            time.sleep(0.1)
    raise TimeoutError(f"Job {job_id} did not complete within {timeout}s.")


def run_benchmark_scenario(
    port: int,
    worker_count: int,
    algorithm: str,
    texts: list[str],
    ort_threads: int,
    model_dir: Path,
) -> dict[str, Any]:
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="nm_bench_") as tmp_dir:
        db_path = Path(tmp_dir) / "bench.db"
        cfg = Settings(
            host="127.0.0.1",
            port=port,
            lan_mode=False,
            worker_token="",
            default_algorithm=algorithm,
            heartbeat_interval=2.0,
            heartbeat_timeout=10.0,
            task_lease_seconds=30.0,
            max_retries=3,
            monitor_interval=1.0,
            db_path=db_path,
            model_dir=model_dir,
        )
        app = create_app(cfg)
        uv_cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        server = uvicorn.Server(uv_cfg)
        server_thread = threading.Thread(target=server.run, daemon=True)
        server_thread.start()

        # Wait for coordinator
        deadline = time.time() + 15.0
        with httpx.Client(base_url=base_url, timeout=2.0) as client:
            while time.time() < deadline:
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except Exception:
                    pass
                time.sleep(0.1)

        procs: list[subprocess.Popen] = []
        try:
            for i in range(worker_count):
                wid = f"bench-w{i + 1}"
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
                        str(ort_threads),
                        "--mode",
                        "local-multi-process",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    cwd=str(PROJECT_ROOT),
                )
                procs.append(p)

            wait_for_workers(base_url, worker_count, timeout=60.0)

            with httpx.Client(base_url=base_url, timeout=15.0) as client:
                # Warm up model pipeline on all workers
                warm_resp = client.post(
                    "/api/jobs",
                    json={
                        "texts": texts[: max(worker_count * 2, 4)],
                        "job_name": f"Warmup ({worker_count}w)",
                        "algorithm": "round_robin",
                        "source": "benchmark_warmup",
                    },
                )
                warm_resp.raise_for_status()
                wait_for_job(base_url, warm_resp.json()["job_id"], timeout=60.0)

                # Measured run
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/jobs",
                    json={
                        "texts": texts,
                        "job_name": f"Bench ({worker_count}w, {algorithm})",
                        "algorithm": algorithm,
                        "source": "benchmark",
                    },
                )
                resp.raise_for_status()
                job_id = resp.json()["job_id"]
                job = wait_for_job(base_url, job_id, timeout=240.0)
                wall_time = max(0.001, time.perf_counter() - t0)

            completed = int(job["completed_tasks"])
            total = int(job["total_tasks"])
            return {
                "label": f"{worker_count} Worker{'s' if worker_count != 1 else ''} — {algorithm.replace('_', ' ').title()}",
                "workers": worker_count,
                "algorithm": algorithm,
                "ort_threads_per_worker": ort_threads,
                "dataset_size": total,
                "total_time_s": round(wall_time, 3),
                "throughput_tps": round(completed / wall_time, 2),
                "avg_latency_ms": job.get("avg_latency_ms") or 0.0,
                "completion_rate": round(100.0 * completed / max(1, total), 1),
                "worker_distribution": job.get("worker_distribution", {}),
            }
        finally:
            for p in procs:
                if p.poll() is None:
                    p.terminate()
            for p in procs:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
            server.should_exit = True
            server_thread.join(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NeuralMesh reproducible inference benchmark")
    parser.add_argument("--size", type=int, default=60, help="Number of dataset entries per scenario (default: 60)")
    parser.add_argument("--multi-workers", type=int, default=3, help="Worker count for multi-worker runs (default: 3)")
    parser.add_argument("--ort-threads", type=int, default=1, help="ONNX Runtime threads per worker (default: 1)")
    parser.add_argument("--base-port", type=int, default=8120, help="Starting port for temporary benchmark coordinators")
    parser.add_argument("--dataset", default=str(SAMPLE_CSV), help="Path to CSV dataset")
    parser.add_argument("--post-to", default=None, help="Optional running coordinator URL to record results into dashboard")
    args = parser.parse_args()

    model_dir = PROJECT_ROOT / "models"
    if not (model_dir / "model_quantized.onnx").exists():
        print("[ERROR] ONNX model not found in models/. Run `python scripts/download_model.py` first.", file=sys.stderr)
        return 1

    texts = load_texts(Path(args.dataset), args.size)
    scenarios = [
        (1, "round_robin"),
        (1, "resource_aware"),
        (args.multi_workers, "round_robin"),
        (args.multi_workers, "resource_aware"),
    ]

    vm = psutil.virtual_memory()
    env_info = {
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "python": platform.python_version(),
        "logical_cores": psutil.cpu_count(logical=True),
        "physical_cores": psutil.cpu_count(logical=False),
        "total_ram_gb": round(vm.total / (1024 ** 3), 2),
        "ort_threads_per_worker": args.ort_threads,
        "shared_physical_cpu": True,
        "note": (
            f"All worker processes ran on the same physical machine "
            f"({psutil.cpu_count(logical=False)} physical / {psutil.cpu_count(logical=True)} logical cores). "
            f"Multi-worker speedups reflect CPU parallelism minus localhost HTTP/IPC overhead."
        ),
    }

    print(f"NeuralMesh Benchmark — dataset={len(texts)} entries, model={DEFAULT_MODEL_NAME}")
    print(f"Environment: {env_info['os']}, {env_info['physical_cores']}P/{env_info['logical_cores']}L cores, {env_info['total_ram_gb']} GB RAM")
    print("Note: All workers share the same physical CPU (local multi-process benchmark).\n")

    results: list[dict[str, Any]] = []
    baseline_time: Optional[float] = None
    for idx, (wc, algo) in enumerate(scenarios):
        print(f"Running scenario {idx + 1}/{len(scenarios)}: {wc} worker(s), {algo} ...")
        res = run_benchmark_scenario(
            port=args.base_port + idx,
            worker_count=wc,
            algorithm=algo,
            texts=texts,
            ort_threads=args.ort_threads,
            model_dir=model_dir,
        )
        if baseline_time is None:
            baseline_time = res["total_time_s"]
        res["speedup_ratio"] = round(baseline_time / res["total_time_s"], 3) if res["total_time_s"] > 0 else 0.0
        results.append(res)
        print(
            f"  -> {res['total_time_s']:.3f}s | {res['throughput_tps']:.2f} tasks/s | "
            f"avg latency {res['avg_latency_ms']:.2f} ms | speedup {res['speedup_ratio']:.2f}x | "
            f"dist={res['worker_distribution']}"
        )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "created_at": time.time(),
        "dataset_name": Path(args.dataset).name,
        "dataset_size": len(texts),
        "model_name": DEFAULT_MODEL_NAME,
        "environment": env_info,
        "results": results,
    }
    latest_path = RESULTS_DIR / "latest_benchmark.json"
    latest_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n[SAVED] {latest_path}")

    if args.post_to:
        try:
            with httpx.Client(base_url=args.post_to.rstrip("/"), timeout=10.0) as client:
                r = client.post("/api/benchmarks/record", json=report)
                r.raise_for_status()
            print(f"[RECORDED] Uploaded benchmark to {args.post_to}")
        except Exception as exc:
            print(f"[WARNING] Could not upload benchmark to {args.post_to}: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
