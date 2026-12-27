# NeuralMesh v1.0.0 — Distributed AI Computing Network

[![License: MIT](https://img.shields.io/badge/License-MIT-cyan.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-purple.svg)](requirements.txt)
[![Inference](https://img.shields.io/badge/Inference-ONNX%20Runtime%20CPU-emerald.svg)](models/README.md)

## Project Overview

**NeuralMesh** is a lightweight, local-first distributed AI inference platform that lets multiple worker processes share real CPU-based sentiment analysis workloads through a central coordinator. It runs without paid APIs, API keys, Docker, cloud subscriptions, or external databases — using **FastAPI**, **WebSockets**, **SQLite (WAL)**, **ONNX Runtime**, **psutil**, and **React + Vite + Tailwind CSS**.

> **Release Scope & Honesty Note (v1.0.0):** Single-machine multi-process execution (`local-multi-process`) has been tested and verified end-to-end on Windows 11. Multi-device LAN execution (`lan-distributed`) is implemented with explicit opt-in binding and token authentication, **but has not yet been verified across multiple separate physical devices**. NeuralMesh v1.0.0 is a demonstrable educational/portfolio release, **not** hardened production infrastructure.

---

## Problem Statement

Running Transformer-based NLP inference locally often hits two practical barriers:

1. **Accessibility:** Most distributed inference demos rely on expensive cloud GPUs, Kubernetes, Docker clusters, or mock/hardcoded responses instead of real local workloads.
2. **Reliability & Observability:** Naive multi-process scripts lack task state tracking, duplicate-result prevention, heartbeat-based failure recovery, scheduling comparisons, and honest host-level resource reporting (avoiding double-counting CPU cores and RAM when multiple workers run on one machine).

NeuralMesh addresses these with a self-contained, reproducible coordinator-worker architecture that runs real **INT8 quantized DistilBERT SST-2** inference on standard CPUs.

---

## Architecture

```mermaid
flowchart LR
    UI["React + Vite Dashboard<br/>(Dark Theme, Live WebSocket)"]
    API["Central Coordinator<br/>(FastAPI + SQLite WAL)"]
    SCHED["Scheduler<br/>(Round-Robin / Resource-Aware)"]
    MON["Health & Lease Monitor<br/>(Timeout + Auto-Reassign)"]
    AGG["Host-Deduplicated Metrics<br/>(Unique Cores / RAM / CPU)"]
    W1["Worker Node 1<br/>(ONNX Runtime + psutil)"]
    W2["Worker Node 2<br/>(ONNX Runtime + psutil)"]
    W3["Worker Node 3<br/>(ONNX Runtime + psutil)"]

    UI <-->|"WS /ws/dashboard<br/>REST /api/*"| API
    API --- SCHED
    API --- MON
    API --- AGG
    W1 <-->|"Register / Heartbeat<br/>Claim / Result"| API
    W2 <-->|"Register / Heartbeat<br/>Claim / Result"| API
    W3 <-->|"Register / Heartbeat<br/>Claim / Result"| API
```

### Task State Machine

Every task persists in SQLite (WAL mode) and transitions atomically:

```text
pending -> running -> completed
              |
              +-> retrying -> running -> completed
              |
              +-> failed (after max_retries)
```

Result submissions are idempotent per `task_id` — duplicate deliveries are rejected with `outcome: "duplicate"` without overwriting completed results.

---

## Key Features

- **Real Local AI Inference:** CPU-only **INT8 quantized DistilBERT SST-2** via `onnxruntime` + `tokenizers` (softmax confidence scores, zero mock responses).
- **Central Coordinator & Persistence:** Worker registration, unique node IDs, heartbeat monitoring, task leases, automatic task reassignment, bounded retries, duplicate-result prevention, and SQLite WAL task/event history.
- **Two Scheduling Algorithms:** Live toggle between **Round-Robin** and **Resource-Aware** (weighted by free CPU, cores, free RAM, and in-flight load).
- **Host-Deduplicated Telemetry:** Multiple worker processes sharing the same physical host (`hostname` + `ip_address`) are grouped so CPU cores, RAM totals, and CPU/RAM percentages are **not** double-counted.
- **Batch Workloads & CSV Support:** Custom text lines, validated UTF-8 CSV upload (5 MB / 5,000-row cap), built-in 120-entry dataset (`sample_data/sentiment_samples.csv`), and formula-safe CSV export.
- **Real-Time Dark Dashboard:** Live WebSocket updates, interactive SVG topology, per-node metrics, job progress bars, inference results table, event log stream, and benchmark comparison view.
- **Reproducible Benchmarking & Failover Testing:** Standalone scripts for single vs multi-worker comparisons and abrupt mid-batch worker termination tests.
- **Security Defaults:** Binds to `127.0.0.1` by default; explicit LAN mode requires a non-empty `NEURALMESH_WORKER_TOKEN` validated with `secrets.compare_digest`; no arbitrary remote code execution.

---

## Technology Stack

| Layer | Technologies |
|-------|-------------|
| Coordinator Backend | Python 3.11+ (tested on 3.14.6), FastAPI, Uvicorn, WebSockets, Pydantic v2 |
| Persistence | SQLite (WAL mode) |
| Worker & AI Inference | ONNX Runtime (CPU), Hugging Face `tokenizers`, NumPy, `psutil`, `httpx` |
| Model | `Xenova/distilbert-base-uncased-finetuned-sst-2-english` (INT8 ONNX, ~65 MB) |
| Frontend Dashboard | React 18, Vite 5, Tailwind CSS 3, Lucide Icons |
| Testing | `pytest`, FastAPI `TestClient`, standalone live failover script |

---

## Project Structure

```text
NeuralMesh/
├── backend/            # FastAPI coordinator, SQLite WAL DB, scheduler, WebSocket hub
├── worker/             # Standalone Python worker, psutil metrics, ONNX Runtime engine
├── frontend/           # React + Vite + Tailwind CSS dark monitoring dashboard
├── models/             # Cached local ONNX model files (gitignored; downloaded by setup)
├── tests/              # pytest suite + controlled live fault-tolerance script
├── benchmarks/         # Reproducible benchmark runner & saved JSON report
├── sample_data/        # 120-entry sentiment_samples.csv demonstration dataset
├── scripts/            # Dependency check, model downloader, failover demo, cluster scripts
├── requirements.txt
├── .env.example
├── .gitignore
├── LICENSE
├── setup.bat           # One-click Windows setup
├── start.bat           # One-click Windows cluster launcher
└── stop.bat            # Stops only NeuralMesh-launched processes
```

---

## Installation Instructions

### Prerequisites

- **Windows 10/11**
- **Python 3.11 or newer** (verified on Python 3.14.6; check "Add Python to PATH" during installation)
- **Node.js LTS (v20+)** and `npm` (verified on Node.js v24.22.1)
- Internet access once during setup to install packages and download the ~65 MB ONNX model

### Option A: One-Click Windows Setup

```bat
git clone <your-repo-url>
cd NeuralMesh
setup.bat
```

`setup.bat` verifies Python and Node.js, installs `requirements.txt`, downloads and verifies the quantized ONNX model, initializes SQLite, builds `frontend/dist`, and creates `.env` from `.env.example`.

### Option B: Manual Setup

```bat
python -m pip install -r requirements.txt
python scripts/download_model.py
python scripts/check_deps.py
cd frontend
npm install
npm run build
cd ..
copy .env.example .env
```

---

## Windows Startup Instructions

### Start the Cluster

```bat
start.bat
```

This launches:
- Central coordinator at `http://127.0.0.1:8000`
- Built React production dashboard at **`http://127.0.0.1:8000`**
- **Three independent local worker processes** (`local-node-1`, `local-node-2`, `local-node-3`) in `local-multi-process` mode

### Stop the Cluster

```bat
stop.bat
```

Reads `.neuralmesh_pids.json` and stops **only** the processes launched by NeuralMesh, leaving unrelated Python and Node processes untouched.

---

## Benchmark Results (Recorded Evidence)

All measurements below were collected on real hardware using `benchmarks/run_benchmark.py` with model warmup enabled before timing. **All workers shared the same physical CPU (`local-multi-process` mode).**

- **Hardware:** Windows 11 · 4 physical / 8 logical cores · 7.74 GB RAM · Python 3.14.6
- **Dataset:** `sample_data/sentiment_samples.csv` (120 entries)
- **Model:** `Xenova/distilbert-base-uncased-finetuned-sst-2-english` (INT8 ONNX, `ort_threads=1`)
- **Raw artifact:** [`benchmarks/results/latest_benchmark.json`](benchmarks/results/latest_benchmark.json)

| Scenario | Workers | Algorithm | Total Time (s) | Throughput (tasks/s) | Avg Latency (ms) | Speedup | Completion | Worker Distribution |
|----------|---------|-----------|---------------|---------------------|------------------|---------|------------|---------------------|
| 1 Worker — Round Robin | 1 | `round_robin` | 2.328 | 51.55 | 9.29 | 1.00x | 100.0% | `bench-w1: 120` |
| 1 Worker — Resource Aware | 1 | `resource_aware` | 2.539 | 47.25 | 10.20 | 0.92x | 100.0% | `bench-w1: 120` |
| 3 Workers — Round Robin | 3 | `round_robin` | 1.824 | 65.79 | 16.38 | 1.28x | 100.0% | `w1: 42, w2: 39, w3: 39` |
| 3 Workers — Resource Aware | 3 | `resource_aware` | 1.765 | 67.97 | 16.24 | 1.32x | 100.0% | `w1: 40, w2: 40, w3: 40` |

**Interpretation:** Per-task latency increased from ~9.29 ms (1 worker) to ~16.24–16.38 ms (3 workers) because all three processes compete for the same 4 physical cores and CPU cache. Aggregate batch throughput still increased by **1.32x** (51.55 → 67.97 tasks/s). The 1-worker Resource-Aware run (`0.92x`) was slightly slower than 1-worker Round-Robin due to run-to-run variance and scoring overhead and is reported as measured.

Reproduce locally:

```bat
python benchmarks/run_benchmark.py --size 120 --multi-workers 3 --ort-threads 1
```

---

## Fault-Tolerance Test Results (Recorded Evidence)

### Controlled Live Cluster Test (`tests/controlled_ft_test.py`)

Executed against a live 3-worker cluster (`local-node-1`, `local-node-2`, `local-node-3`) using `resource_aware` scheduling (`heartbeat_timeout=6.0s`, `task_lease_seconds=15.0s`, `max_retries=3`):

- **Job ID:** `job-65308183` (`240` tasks = `2×` `sample_data/sentiment_samples.csv`)
- **Failure injected:** Abruptly killed `local-node-2` (PID `31688`) at `15:15:02.902 UTC` while it held unfinished task `t-b1e8498fac6e` (`seq_index=17`, `attempt=1`)
- **Recovery timeline:**
  - Heartbeat timeout detected at `15:15:07.779 UTC` (`6.6s` since last heartbeat; **`4.972s`** client-observed after kill)
  - Task `t-b1e8498fac6e` automatically reassigned to `local-node-1` as **`attempt=2`** at `15:15:07.779 UTC`
  - Job completed at `15:15:07.810 UTC` (**`5.400s`** total elapsed, `44.99 tasks/s`, `14.64 ms` avg latency)
- **Integrity results:**
  - Completion rate: **`240 / 240` (`100.0%`)**
  - Failed tasks: **`0`**
  - Unique `task_id`s / completed rows: **`240 / 240`** (zero missing, zero duplicates)
  - Retried tasks (`attempts > 1`): **`1`** (`t-b1e8498fac6e`, `attempts=2`, completed by `local-node-1`, `NEGATIVE`, confidence `0.999788`)
  - Worker distribution: `local-node-1: 118`, `local-node-3: 116`, `local-node-2: 6` (before termination)
- **Reconnection verification:**
  - Restarted `local-node-2` (new PID `1816`); reconnected in **`2.070s`** (`15:15:09.762 UTC`)
  - Post-reconnect 6-task `round_robin` sanity job (`job-6dcc3134`): `6/6` completed (`local-node-1: 2`, `local-node-2: 1`, `local-node-3: 3`)

Recorded coordinator event logs:

```text
[21] 15:15:02.479 UTC [INFO   ] [job]             Submitted job job-65308183 ('Controlled Fault-Tolerance Test (240 tasks)'): 240 task(s) using resource_aware scheduler.
[22] 15:15:07.779 UTC [ERROR  ] [fault_tolerance] Heartbeat timeout detected for worker local-node-2 (6.6s). Requeued 1 task(s), failed 0.
[23] 15:15:07.779 UTC [INFO   ] [fault_tolerance] Reassigned task t-b1e8498fac6e (attempt 2) to worker local-node-1.
[24] 15:15:07.810 UTC [INFO   ] [job]             Job job-65308183 finished with status 'completed'.
[25] 15:15:09.762 UTC [INFO   ] [worker]          Worker local-node-2 reconnected (Ganesha, 8 cores, 7.7 GB RAM, local-multi-process).
```

Reproduce on a running cluster:

```bat
python tests/controlled_ft_test.py --coordinator http://127.0.0.1:8000 --worker-id local-node-2 --batch-size 240
```

Or run the isolated self-contained demo (starts/cleans up its own coordinator and workers):

```bat
python scripts/fault_tolerance_demo.py --batch-size 80
```

---

## Multi-Device LAN Connection Instructions

> **Verification Status:** **Implemented, not yet verified across separate physical devices.** All recorded tests and benchmarks in v1.0.0 were executed in `local-multi-process` mode on a single Windows 11 laptop.

To connect a second laptop on the same trusted private Wi-Fi network:

1. On the **coordinator PC**, generate a shared authentication token:
   ```bat
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
2. Update `.env` on the coordinator PC (do **not** commit `.env`):
   ```env
   NEURALMESH_LAN_MODE=true
   NEURALMESH_WORKER_TOKEN=<your-generated-token>
   ```
3. Run `start.bat` on the coordinator PC and allow Python through Windows Defender Firewall for **Private networks** only.
4. Note the coordinator PC's local IPv4 address using `ipconfig` (e.g., `192.168.1.50`).
5. On each **secondary worker PC** (after installing `requirements.txt` and running `python scripts/download_model.py`):
   ```bat
   python -m worker.worker --coordinator http://192.168.1.50:8000 --worker-id laptop-b --token <your-generated-token> --mode lan-distributed
   ```

---

## Verification & Testing

Run the automated unit, integration, and end-to-end test suite:

```bat
python -m pytest -v
```

Run the standalone frontend production build check:

```bat
cd frontend
npm run build
```

---

## Security Notes

- Default binding is **`127.0.0.1`** (localhost only).
- Explicit `NEURALMESH_LAN_MODE=true` is required to bind `0.0.0.0`, and startup refuses `0.0.0.0` without `NEURALMESH_WORKER_TOKEN`.
- No arbitrary remote code execution: workers only execute fixed local ONNX inference on validated text inputs.
- Uploaded CSV files are checked for `.csv` extension, UTF-8 encoding, 5 MB max size, and 5,000 max rows; exported CSV cells sanitize leading formula characters (`=`, `+`, `-`, `@`).
- Secrets stay in `.env` (gitignored) and are never logged.

---

## Known Limitations

- **Single-machine verification only:** Multi-device `lan-distributed` execution has not yet been tested across separate physical machines.
- **Not production-ready:** No built-in TLS, no user authentication on the dashboard/REST job endpoints, single-coordinator architecture (no coordinator HA/raft), and SQLite persistence rather than a clustered message broker.
- **Binary sentiment model:** `distilbert-base-uncased-finetuned-sst-2-english` outputs `POSITIVE` / `NEGATIVE` only; neutral inputs map to the closer polarity.
- **HTTP pull polling:** Workers poll `/api/worker/claim` over HTTP (`80 ms` idle interval), trading a small IPC latency cost for reliability and simple reconnect logic on Windows.
- **Shared-CPU contention:** Local multi-process workers share one physical CPU, RAM pool, and cache; true horizontal scaling requires multiple physical devices.
- **Node memory overhead:** Running 3 local worker processes alongside a browser and IDE consumes significant RAM on 8 GB machines (~60–70 MB+ per worker process once ONNX weights are loaded).

---

## Future Roadmap

- Verify and benchmark `lan-distributed` mode across 2–3 separate physical laptops on a private Wi-Fi network.
- Add optional multi-class / 3-label (positive / neutral / negative) ONNX sentiment model selection.
- Replace HTTP polling with persistent authenticated WebSocket task streaming for lower per-task latency.
- Add TLS reverse-proxy setup guide and dashboard authentication options for shared lab networks.
- Add GitHub Actions CI running `pytest` and `frontend` production builds on every push.

---

## 60-Second LinkedIn Demonstration Script

- **0–10s (Hook):** Open the live dashboard at `http://127.0.0.1:8000` showing 3 connected worker nodes and deduplicated host CPU/RAM/core metrics.  
  *"I built NeuralMesh — a local-first distributed AI inference network running real DistilBERT ONNX sentiment analysis across multiple worker processes. No paid APIs, no Docker, no fake metrics."*
- **10–25s (Real Workload):** Select **Sample (120)** and click **Dispatch Batch**. Show the progress bar updating live over WebSockets, per-worker completion counts, and real confidence scores streaming into the results table.
- **25–42s (Fault Tolerance Proof):** Run `python tests/controlled_ft_test.py` (or show the recorded event logs).  
  *"When I killed worker `local-node-2` mid-batch on a 240-task job, the coordinator detected the heartbeat timeout in under 5 seconds, reassigned the interrupted task to `local-node-1`, and finished 240/240 tasks with zero duplicates. Restarting the worker brought it right back online in 2 seconds."*
- **42–55s (Honest Benchmarks):** Show the Benchmark panel and explain honestly: *"On a single 4-core laptop, per-task latency rises slightly from contention, yet batch throughput climbs 1.32x — from 51.55 to 67.97 tasks/s."*
- **55–60s (Close):** *"Built with Python, FastAPI, ONNX Runtime, SQLite, psutil, and React. Open-sourced on GitHub — link in the comments."*

---

## License

MIT License — see [LICENSE](LICENSE).
