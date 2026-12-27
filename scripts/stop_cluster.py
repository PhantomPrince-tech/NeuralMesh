"""Stop ONLY the processes launched by NeuralMesh using .neuralmesh_pids.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import psutil

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PID_FILE = PROJECT_ROOT / ".neuralmesh_pids.json"


def _stop_pid_tree(pid: int, name: str) -> None:
    try:
        proc = psutil.Process(pid)
    except psutil.NoSuchProcess:
        print(f"  [ALREADY STOPPED] {name} (PID {pid})")
        return

    # Verify the process looks like a NeuralMesh-launched Python or Node process
    try:
        exe_name = proc.name().lower()
    except psutil.Error:
        exe_name = ""
    if not any(tag in exe_name for tag in ("python", "node", "cmd", "uvicorn", "conhost")):
        print(f"  [SKIPPED] PID {pid} ({exe_name}) does not match expected NeuralMesh runtime.")
        return

    children = proc.children(recursive=True)
    for child in children:
        try:
            child.terminate()
        except psutil.Error:
            pass

    try:
        proc.terminate()
    except psutil.Error:
        pass

    _, alive = psutil.wait_procs([proc] + children, timeout=4.0)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    print(f"  [STOPPED] {name} (PID {pid})")


def main() -> int:
    if not PID_FILE.exists():
        print("[INFO] No running NeuralMesh PID manifest (.neuralmesh_pids.json) found.")
        return 0

    try:
        data = json.loads(PID_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[WARNING] Could not read {PID_FILE}: {exc}")
        return 1

    processes = data.get("processes", [])
    print(f"Stopping {len(processes)} NeuralMesh process(es)...")
    for entry in reversed(processes):
        pid = entry.get("pid")
        name = entry.get("name", "unknown")
        if isinstance(pid, int):
            _stop_pid_tree(pid, name)

    PID_FILE.unlink(missing_ok=True)
    print("[OK] NeuralMesh shutdown complete. Other system processes were not touched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
