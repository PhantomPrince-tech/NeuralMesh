"""Start the full NeuralMesh cluster (backend, frontend, 3 local workers) and record PIDs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

PID_FILE = PROJECT_ROOT / ".neuralmesh_pids.json"
LOG_DIR = PROJECT_ROOT / "logs"


def _spawn(cmd: list[str], cwd: Path, log_name: str, env: dict[str, str]) -> subprocess.Popen:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / log_name
    log_file = log_path.open("w", encoding="utf-8")
    kwargs: dict = {
        "cwd": str(cwd),
        "stdin": subprocess.DEVNULL,
        "stdout": log_file,
        "stderr": subprocess.STDOUT,
        "env": env,
    }
    if os.name == "nt":
        # Detach gently into its own process group so stop_cluster.py can stop only our processes
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)


def _wait_for_http(url: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    with httpx.Client(timeout=2.0) as client:
        while time.time() < deadline:
            try:
                r = client.get(url)
                if r.status_code == 200:
                    return True
            except Exception:
                pass
            time.sleep(0.3)
    return False


def main() -> int:
    if PID_FILE.exists():
        print("[INFO] Existing .neuralmesh_pids.json found. Stopping previous NeuralMesh processes first...")
        subprocess.run([sys.executable, str(PROJECT_ROOT / "scripts" / "stop_cluster.py")], check=False)

    port = int(os.getenv("NEURALMESH_PORT", "8000"))
    host = os.getenv("NEURALMESH_HOST", "127.0.0.1")
    lan_mode = os.getenv("NEURALMESH_LAN_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}
    bind_host = "0.0.0.0" if lan_mode else host
    token = os.getenv("NEURALMESH_WORKER_TOKEN", "").strip()
    worker_count = max(1, int(os.getenv("NEURALMESH_WORKER_COUNT", "3")))
    ort_threads = max(1, int(os.getenv("NEURALMESH_ORT_THREADS", "1")))

    if lan_mode and not token:
        print("[ERROR] LAN mode requires NEURALMESH_WORKER_TOKEN in .env.", file=sys.stderr)
        return 1

    model_path = PROJECT_ROOT / "models" / "model_quantized.onnx"
    if not model_path.exists():
        print("[ERROR] Local ONNX model missing. Run setup.bat or `python scripts/download_model.py` first.", file=sys.stderr)
        return 1

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONPATH"] = str(PROJECT_ROOT)

    entries: list[dict] = []

    print(f"Starting NeuralMesh coordinator on http://{bind_host}:{port} ...")
    backend_proc = _spawn(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            bind_host,
            "--port",
            str(port),
        ],
        cwd=PROJECT_ROOT,
        log_name="backend.log",
        env=env,
    )
    entries.append({"name": "coordinator", "pid": backend_proc.pid})

    coord_url = f"http://127.0.0.1:{port}"
    if not _wait_for_http(f"{coord_url}/api/health", timeout=25.0):
        print("[ERROR] Coordinator failed to start. Check logs/backend.log", file=sys.stderr)
        PID_FILE.write_text(json.dumps({"processes": entries}, indent=2), encoding="utf-8")
        return 1
    print(f"[OK] Coordinator healthy at {coord_url}")

    # Launch frontend: prefer Vite dev server if npm & node_modules exist, otherwise backend serves dist/
    dashboard_url = coord_url
    frontend_dir = PROJECT_ROOT / "frontend"
    npm_exe = shutil.which("npm.cmd") or shutil.which("npm")
    dist_exists = (frontend_dir / "dist" / "index.html").exists()

    if dist_exists:
        print(f"[OK] Serving built production frontend directly from coordinator: {dashboard_url}")
    elif npm_exe and (frontend_dir / "node_modules").exists():
        print("Starting Vite frontend dev server on http://127.0.0.1:5173 ...")
        fe_proc = _spawn(
            [npm_exe, "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173"],
            cwd=frontend_dir,
            log_name="frontend.log",
            env=env,
        )
        entries.append({"name": "frontend", "pid": fe_proc.pid})
        dashboard_url = "http://127.0.0.1:5173"
        if _wait_for_http(dashboard_url, timeout=20.0):
            print(f"[OK] Frontend ready at {dashboard_url}")
        else:
            print("[WARNING] Frontend did not respond yet. Check logs/frontend.log")
    else:
        print("[WARNING] Frontend dependencies not installed. Run setup.bat to build the dashboard.")

    # Launch local independent worker processes
    print(f"Launching {worker_count} independent local worker process(es)...")
    for i in range(1, worker_count + 1):
        wid = f"local-node-{i}"
        cmd = [
            sys.executable,
            "-m",
            "worker.worker",
            "--coordinator",
            coord_url,
            "--worker-id",
            wid,
            "--ort-threads",
            str(ort_threads),
            "--mode",
            "local-multi-process",
        ]
        if token:
            cmd.extend(["--token", token])
        wp = _spawn(cmd, cwd=PROJECT_ROOT, log_name=f"{wid}.log", env=env)
        entries.append({"name": wid, "pid": wp.pid})
        print(f"  [STARTED] {wid} (PID {wp.pid})")

    PID_FILE.write_text(
        json.dumps(
            {
                "started_at": time.time(),
                "dashboard_url": dashboard_url,
                "coordinator_url": coord_url,
                "processes": entries,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Wait briefly for workers to finish loading ONNX model and register
    deadline = time.time() + 45.0
    online = 0
    with httpx.Client(timeout=3.0) as client:
        while time.time() < deadline:
            try:
                online = int(client.get(f"{coord_url}/api/health").json().get("online_workers", 0))
                if online >= worker_count:
                    break
            except Exception:
                pass
            time.sleep(0.5)

    print("\n" + "=" * 62)
    print("  NeuralMesh Distributed AI Computing Network is RUNNING")
    print("=" * 62)
    print(f"  Dashboard URL   : {dashboard_url}")
    print(f"  API Health      : {coord_url}/api/health")
    print(f"  Online Workers  : {online}/{worker_count} (local-multi-process)")
    print(f"  LAN Mode        : {'ENABLED (auth token active)' if lan_mode else 'DISABLED (localhost only)'}")
    print(f"  Logs Directory  : {LOG_DIR}")
    print("  Stop Command    : stop.bat")
    print("=" * 62)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
