# NeuralMesh — Distributed AI Computing Network

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-7C3AED.svg)](requirements.txt)
[![Inference](https://img.shields.io/badge/Inference-ONNX%20Runtime%20CPU-10B981.svg)](models/README.md)
[![Dashboard](https://img.shields.io/badge/Dashboard-React%20%2B%20Vite%20%2B%20Chart.js-2563EB.svg)](frontend/package.json)

**NeuralMesh** is a local-first distributed CPU AI inference platform built with **FastAPI**, **WebSockets**, **SQLite (WAL)**, **ONNX Runtime**, **psutil**, and **React + Vite + Tailwind CSS + Chart.js**. It coordinates multiple independent worker processes to execute real **INT8 quantized DistilBERT SST-2** sentiment classification workloads with live telemetry, two scheduling algorithms, heartbeat-based fault recovery, idempotent result aggregation, reproducible benchmarking, and CSV import/export.

> **Scope & Verification Note:** All benchmarks and fault-tolerance results reported below were collected using **three local worker processes sharing a single Windows 11 laptop** (`local-multi-process` mode). Multi-device LAN execution (`lan-distributed` mode) is implemented with explicit opt-in binding and token authentication, **but has not yet been tested across separate physical devices**. NeuralMesh is a demonstrable engineering/portfolio project rather than hardened multi-host production infrastructure.

---

## Dashboard Screenshots

### Overview (Light Mode — Live Cluster Telemetry)
Real-time KPI cards with host-deduplicated core/RAM aggregation, interactive curved SVG network topology with live CPU utilization rings, dual-line CPU & memory history, throughput, rolling Avg & P95 inference latency, and mutually exclusive task status doughnut.

![NeuralMesh Overview Dashboard](docs/images/overview.png)

### Scheduler Benchmark Comparison
Sequential warmed-up comparison of single worker, Round Robin, and Resource-Aware scheduling across 50, 100, and 200 tasks (3 trials each), displaying throughput, speedup ratio, Avg/P95 latency, CPU %, peak RAM, and failure count.

![NeuralMesh Scheduler Benchmark Comparison](docs/images/scheduler-comparison.png)

---

## 1. Project Overview & Real-World Problem Statement

Running NLP Transformer inference outside a cloud account often runs into two engineering gaps:

1. **Dependence on paid APIs or heavy infrastructure:** Many distributed AI demos rely on cloud GPUs, API keys, Docker/Kubernetes stacks, or hardcoded mock outputs.
2. **Missing distributed-systems rigor:** Simple multiprocessing scripts rarely track persistent task states, prevent duplicate result writes, recover from mid-batch worker crashes, compare schedulers fairly, or deduplicate shared host metrics (avoiding reporting 3 processes on an 8-core machine as "24 cores").

NeuralMesh solves these with a self-contained coordinator–worker system that runs **real quantized Transformer inference on standard CPUs** with persistent state, fault recovery, honest benchmarking, and an offline-bundled monitoring dashboard (zero external fonts or CDN dependencies).

---

## 2. Key Features

- **Real CPU AI Inference:** Runs `Xenova/distilbert-base-uncased-finetuned-sst-2-english` (INT8 ONNX, ~65 MB) via `onnxruntime` + `tokenizers`, outputting `POSITIVE` / `NEGATIVE` labels with softmax confidence and exact per-task execution time (`ms`).
- **Central Coordinator & SQLite Persistence:** Worker registration, unique node IDs, task queue management, atomic state transitions (`pending`, `running`, `retrying`, `completed`, `failed`), duplicate-result prevention per `task_id`, and persistent history in SQLite WAL mode.
- **Two Selectable Schedulers:** Switch live between **Round-Robin** and **Resource-Aware** scheduling (scoring free CPU, logical cores, free RAM, and in-flight load).
- **Heartbeat Monitoring & Automatic Failover:** Background health & lease monitor detects dead workers (`heartbeat_timeout`), expires stuck leases (`task_lease_seconds`), requeues unfinished tasks up to `max_retries`, and reassigns them to healthy workers.
- **Host-Deduplicated Telemetry & Process Metrics:** Groups workers by `(hostname, ip_address)` so CPU cores, total RAM, and utilization percentages are never double-counted; expandable worker rows distinguish **host-level metrics** from **individual worker process metrics** (`PID`, process CPU%, process RSS MB).
- **Real-Time Monitoring Dashboard:** Light-first enterprise UI (plus Dark mode toggle), collapsible 9-view sidebar, single WebSocket connection (`/ws/dashboard`), 6 Chart.js charts updated in-place (`.update('none')`), interactive zoom/pan SVG topology (animates packets **only** during real active/dispatched tasks), and `1m / 5m / 15m / 1h` history filters backed by a bounded ring buffer (`deque(maxlen=3600)`).
- **Batch CSV Import & Export:** Custom text lines, validated drag-and-drop UTF-8 CSV upload (5 MB / 5,000-row limit), built-in 120-entry dataset (`sample_data/sentiment_samples.csv`), and formula-injection-sanitized CSV export.
- **Security Defaults:** Localhost binding (`127.0.0.1`) by default; explicit `NEURALMESH_LAN_MODE=true` required to bind `0.0.0.0` and refuses startup without `NEURALMESH_WORKER_TOKEN` (validated via `secrets.compare_digest`). No arbitrary remote code execution.

---

## 3. System Architecture

```mermaid
flowchart LR
    UI["React + Vite Dashboard<br/>(Chart.js, Inter bundled offline)"]
    WS["WebSocket Hub<br/>(/ws/dashboard)"]
    API["Central Coordinator<br/>(FastAPI + REST API)"]
    DB[("SQLite (WAL)<br/>workers / jobs / tasks / events / benchmarks")]
    SCHED["Task Scheduler<br/>(Round-Robin / Resource-Aware)"]
    MON["Health & Lease Monitor<br/>(Timeout + Auto-Reassign + 1s Telemetry)"]
    W1["Worker 1<br/>(ONNX Runtime + psutil)"]
    W2["Worker 2<br/>(ONNX Runtime + psutil)"]
    W3["Worker 3<br/>(ONNX Runtime + psutil)"]

    UI <-->|"WS snapshot push"| WS
    UI <-->|"REST /api/*"| API
    WS --- API
    API --- DB
    API --- SCHED
    API --- MON
    W1 <-->|"Register / Heartbeat<br/>Claim / Result"| API
    W2 <-->|"Register / Heartbeat<br/>Claim / Result"| API
    W3 <-->|"Register / Heartbeat<br/>Claim / Result"| API
```

### Task Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> running: Scheduler assigns worker + lease
    running --> completed: Valid result recorded (idempotent)
    running --> retrying: Worker disconnect / timeout / error (attempts < max_retries)
    retrying --> running: Reassigned to healthy worker
    running --> failed: Max retries exceeded
    completed --> [*]
    failed --> [*]
```

---

## 4. Coordinator & Worker Communication

Workers communicate with the coordinator over HTTP REST using `httpx` (with optional `X-NeuralMesh-Token` header in LAN mode), while the dashboard receives live state pushes over a single WebSocket (`/ws/dashboard`).

| Direction | Endpoint | Purpose |
|-----------|----------|---------|
| Worker → Coord | `POST /api/worker/register` | Registers node ID, host hardware specs, process PID/RSS, deployment mode, and model readiness |
| Worker → Coord | `POST /api/worker/heartbeat` | Reports periodic real `psutil` host & process CPU/RAM telemetry and active task count |
| Worker → Coord | `POST /api/worker/claim` | Polls for tasks specifically assigned to that `worker_id` by the coordinator's scheduler |
| Worker → Coord | `POST /api/worker/result` | Submits prediction, softmax confidence, scores, and execution time (`outcome: "duplicate"` rejected idempotently) |
| Worker → Coord | `POST /api/worker/disconnect` | Graceful shutdown notification triggering immediate task requeue |
| Dashboard ↔ Coord | `WS /ws/dashboard` | Pushes real-time snapshots (summary, workers, jobs, results, events, telemetry history, dispatch pulses) |
| Dashboard → Coord | `GET /api/metrics/history` | Fetches bounded timestamped history for `1m / 5m / 15m / 1h` filters |
| Dashboard → Coord | `POST /api/jobs` · `/api/jobs/upload-csv` | Submits custom text or validated CSV batches |
| Dashboard → Coord | `GET /api/jobs/{job_id}/export` | Streams completed results as formula-safe CSV |
| Dashboard → Coord | `POST /api/algorithm` | Switches live scheduling algorithm |
| Dashboard → Coord | `POST /api/benchmarks/run` | Runs sequential warmed-up benchmark across active workers |

Workers automatically re-register with exponential backoff (`1s` → `10s`) after temporary connection errors or coordinator restarts.

---

## 5. Round Robin vs Resource-Aware Scheduling

Implemented in [`backend/scheduler.py`](backend/scheduler.py):

- **Round-Robin (`round_robin`):** Orders eligible online workers deterministically by `worker_id` and advances a cyclic cursor across ready workers. Guarantees near-equal task counts across identical nodes (verified: `5 / 5 / 5` on a 15-task batch and `180 / 180` across 3 trials on 2 workers).
- **Resource-Aware (`resource_aware`):** Computes a real-time capacity score for each eligible worker:
  - **55%** free CPU capacity weighted by logical core factor (`0.4 + 0.075 × cores`, capped at `1.0`)
  - **25%** free RAM fraction (with an extra `0.5×` penalty above `90%` RAM utilization)
  - **20%** spare concurrency headroom (`1 - active_tasks / max_concurrency`)
  - Ties break by fewest active tasks, lowest average latency, then `worker_id`.

On homogeneous local workers sharing one CPU, both algorithms produce balanced splits and close throughput. Resource-Aware provides its main design advantage when nodes differ in CPU cores, available RAM, or background load.

---

## 6. Heartbeat Monitoring & Automatic Fault Recovery

Implemented in [`backend/coordinator.py`](backend/coordinator.py) and [`backend/database.py`](backend/database.py):

1. Each worker sends heartbeats every `NEURALMESH_HEARTBEAT_INTERVAL` seconds (default `2.0s`).
2. A background monitor thread checks every `NEURALMESH_MONITOR_INTERVAL` seconds (default `1.0s`).
3. If a worker is silent longer than `NEURALMESH_HEARTBEAT_TIMEOUT` (default `6.0s`), the coordinator marks it `offline`, logs a `fault_tolerance` error event, and requeues all `running` tasks assigned to that worker as `retrying` (or `failed` if `attempts >= max_retries`).
4. Task leases (`NEURALMESH_TASK_LEASE_SECONDS`, default `15.0s`) provide a second safety net if a worker stays reachable but stalls mid-task.
5. Atomic SQLite `UPDATE ... WHERE task_id = ? AND state = 'running' AND attempts = ?` prevents late or duplicate results from overwriting a completed task or corrupting job counts.
6. On coordinator startup, stale `online` workers are marked `offline` and orphaned `running` tasks are requeued cleanly.

---

## 7. Technology Stack

| Layer | Technologies |
|-------|-------------|
| Backend / Coordinator | Python 3.11+ (tested on 3.14.6), FastAPI, Uvicorn, WebSockets, Pydantic v2, `python-dotenv`, `python-multipart` |
| Persistence | SQLite 3 (WAL mode) |
| Worker & AI Inference | `onnxruntime` (CPU), Hugging Face `tokenizers` (supports `>=1.0` compile API and `<1.0`), NumPy, `psutil`, `httpx` |
| Pretrained Model | `Xenova/distilbert-base-uncased-finetuned-sst-2-english` (INT8 quantized ONNX, ~65 MB) |
| Frontend Dashboard | React 18, Vite 5, Tailwind CSS 3, Chart.js 4, Lucide Icons, `@fontsource/inter` (bundled locally) |
| Testing & Tooling | `pytest`, FastAPI `TestClient`, standalone live failover script |

---

## 8. Installation & Execution Instructions

### Prerequisites

- **Windows 10/11**
- **Python 3.11+** (tested on 3.14.6; check "Add Python to PATH" during install)
- **Node.js LTS (v20+)** and `npm` (tested on v24.22.1)
- Internet access once during setup to install packages and cache the ~65 MB ONNX model

### One-Click Setup (Windows)

```bat
git clone https://github.com/PhantomPrince-tech/NeuralMesh.git
cd NeuralMesh
setup.bat
```

`setup.bat` detects Python/Node, installs `requirements.txt`, downloads and verifies the cached ONNX model in `models/`, initializes SQLite, builds `frontend/dist`, and creates `.env` from `.env.example`.

### Manual Setup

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

### Start & Stop the Cluster

```bat
start.bat
```

Opens coordinator + built production dashboard at **`http://127.0.0.1:8000`** and launches **3 independent local worker processes** (`local-node-1`, `local-node-2`, `local-node-3`).

```bat
stop.bat
```

Reads `.neuralmesh_pids.json` and stops **only** the processes launched by NeuralMesh.

### Run Automated Tests & Scripts

```bat
python -m pytest -v
python benchmarks/comprehensive_benchmark.py --sizes 50,100,200 --trials 3 --ort-threads 1
python tests/controlled_ft_test.py --coordinator http://127.0.0.1:8000 --worker-id local-node-2 --batch-size 120
python scripts/fault_tolerance_demo.py --batch-size 80
```

### Multi-Device LAN Setup (Same Private Wi-Fi — Not Yet Verified Multi-Host)

1. Generate a shared token on the coordinator PC:
   ```bat
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
2. Set in `.env` on the coordinator PC (never commit `.env`):
   ```env
   NEURALMESH_LAN_MODE=true
   NEURALMESH_WORKER_TOKEN=<your-generated-token>
   ```
3. Run `start.bat` and allow Python on **Private networks** in Windows Firewall.
4. On a second PC (after installing dependencies and downloading the model):
   ```bat
   python -m worker.worker --coordinator http://<COORDINATOR_LAN_IP>:8000 --worker-id laptop-b --token <your-generated-token> --mode lan-distributed
   ```

---

## 9. Actual Benchmark Results

> **Environment Note:** Every benchmark below was executed using **local worker processes sharing a single physical machine** (`Windows 11 · 4 physical / 8 logical cores · 7.74 GB RAM · Python 3.14.6 · ort_threads=1`). Live cluster workers were stopped during benchmark runs to avoid RAM contention. Models were warmed up before timing and each configuration ran **3 repeated trials**.

### A. Scaling Benchmark — 1, 2, and 3 Workers (`n=120` Validated Rows)

Raw artifact: [`benchmarks/results/scaling_1_2_3_benchmark.json`](benchmarks/results/scaling_1_2_3_benchmark.json)

| Configuration | Time (s) ± std | Throughput | Avg (ms) | P95 (ms) | CPU % | Peak RAM | Failed | Speedup | Distribution (3 trials) |
|---------------|----------------|------------|----------|----------|-------|----------|--------|---------|-------------------------|
| 1 Worker (Baseline) | 2.617 ± 0.464 | 46.91 /s | 10.66 | 15.51 | 49.3% | 90.4% (7.00G) | 0 | **1.00x** | `w1: 360` |
| 2 Workers — Round Robin | 1.799 ± 0.209 | 67.35 /s | 12.99 | 18.28 | 51.3% | 90.3% (6.99G) | 0 | **1.46x** | `w1: 180, w2: 180` |
| 2 Workers — Resource Aware | 1.663 ± 0.115 | 72.40 /s | 12.16 | 16.61 | 47.4% | 88.7% (6.87G) | 0 | **1.57x** | `w1: 180, w2: 180` |
| 3 Workers — Round Robin | 1.574 ± 0.096 | 76.42 /s | 15.24 | 20.18 | 56.6% | 89.1% (6.90G) | 0 | **1.66x** | `w1: 121, w2: 120, w3: 119` |
| 3 Workers — Resource Aware | 1.564 ± 0.107 | 76.97 /s | 15.66 | 20.49 | 62.0% | 88.7% (6.86G) | 0 | **1.67x** | `w1: 121, w2: 119, w3: 120` |

### B. Dataset-Size Benchmark — 50, 100, and 200 Tasks (3 Trials Each)

Raw artifact: [`benchmarks/results/comprehensive_benchmark.json`](benchmarks/results/comprehensive_benchmark.json)

| Configuration | Size | Time (s) ± std | Throughput | Avg (ms) | P95 (ms) | CPU % | Peak RAM | Failed | Speedup |
|---------------|------|----------------|------------|----------|----------|-------|----------|--------|---------|
| 1 Worker (Baseline) | 50 | 0.940 ± 0.203 | 54.76 /s | 9.02 | 14.36 | 35.9% | 90.3% (6.99G) | 0 | 1.00x |
| 1 Worker (Baseline) | 100 | 2.099 ± 0.481 | 49.15 /s | 9.90 | 14.61 | 50.0% | 91.5% (7.08G) | 0 | 1.00x |
| 1 Worker (Baseline) | 200 | 4.493 ± 0.433 | 44.78 /s | 10.27 | 14.03 | 50.3% | 90.3% (6.99G) | 0 | 1.00x |
| 3 Workers — Round Robin | 50 | 0.847 ± 0.069 | 59.28 /s | 18.84 | 24.26 | 82.3% | 91.9% (7.12G) | 0 | **1.11x** |
| 3 Workers — Round Robin | 100 | 1.327 ± 0.185 | 76.28 /s | 15.94 | 20.21 | 70.9% | 90.0% (6.96G) | 0 | **1.58x** |
| 3 Workers — Round Robin | 200 | 2.897 ± 0.076 | 69.07 /s | 15.74 | 19.67 | 71.4% | 89.7% (6.95G) | 0 | **1.55x** |
| 3 Workers — Resource Aware | 50 | 0.812 ± 0.176 | 63.49 /s | 17.29 | 25.60 | 70.4% | 89.5% (6.93G) | 0 | **1.16x** |
| 3 Workers — Resource Aware | 100 | 1.317 ± 0.054 | 76.03 /s | 15.69 | 19.81 | 72.2% | 88.7% (6.86G) | 0 | **1.59x** |
| 3 Workers — Resource Aware | 200 | 2.777 ± 0.182 | 72.23 /s | 15.12 | 19.40 | 71.4% | 88.2% (6.82G) | 0 | **1.62x** |

**Key takeaway:** Per-task latency rises from ~9–11 ms (1 worker) to ~15–19 ms (3 workers) due to shared physical core/cache contention, while total batch throughput improves by **1.11x–1.16x** at `n=50` and **1.55x–1.67x** at `n=100–200`.

### C. Sentiment Model Accuracy (All 120 Validated Rows, Unmodified SST-2 Model)

| | Predicted `POSITIVE` | Predicted `NEGATIVE` |
|---|---|---|
| **Actual `POSITIVE` (60)** | **42 (TP)** | **18 (FN)** |
| **Actual `NEGATIVE` (60)** | **0 (FP)** | **60 (TN)** |

- **Accuracy:** `85.00%` (`102/120`) · **Precision:** `100.00%` · **Recall:** `70.00%` · **F1:** `82.35%`
- Raw tokenization, attention masks, logits, and `id2label` (`{0: "NEGATIVE", 1: "POSITIVE"}`) were audited and verified correct; all 18 false negatives are technical/DevOps sentences (e.g., containing words like `"cut"`, `"downtime"`, `"failover"`, `"race condition"`) reflecting domain shift from the SST-2 movie-review training set.

---

## 10. Fault-Tolerance Testing Evidence

Executed via [`tests/controlled_ft_test.py`](tests/controlled_ft_test.py) against a live 3-worker cluster (`heartbeat_timeout=6.0s`, `task_lease_seconds=15.0s`, `max_retries=3`):

- **Job:** `job-9f05e398` (`120` tasks, `resource_aware`)
- **Injected fault:** Killed `local-node-2` (PID `28844`) mid-batch at `13:37:55.998 UTC`
- **Heartbeat timeout detected:** `13:38:01.908 UTC` (`6.0s` server silence / **`6.062s`** client-observed)
- **Automatic reassignment:** Task `t-fbd655dd1ff8` (`seq=18`) reassigned as `attempt=2` to `local-node-1` at `13:38:01.909 UTC` → completed `POSITIVE` (`0.999886`)
- **Outcome:** **`120/120` completed**, **`0` failed**, **`0` missing**, **`0` duplicates** (`local-node-1: 58`, `local-node-3: 56`, `local-node-2: 6`) in **`6.496s`**
- **Recovery & reconnection:** Restarted `local-node-2` (new PID `27468`) reconnected in **`1.549s`**; post-reconnect sanity job (`job-2d3286e5`) completed **`6/6`** (`local-node-1: 2`, `local-node-2: 1`, `local-node-3: 3`). All `3/3` workers confirmed online 10s post-exit.

```text
[135] 13:37:55.568 UTC [INFO   ] [job]             Submitted job job-9f05e398 ('Controlled Fault-Tolerance Test (120 tasks)'): 120 task(s) using resource_aware scheduler.
[136] 13:38:01.908 UTC [ERROR  ] [fault_tolerance] Heartbeat timeout detected for worker local-node-2 (6.0s). Requeued 1 task(s), failed 0.
[137] 13:38:01.909 UTC [INFO   ] [fault_tolerance] Reassigned task t-fbd655dd1ff8 (attempt 2) to worker local-node-1.
[138] 13:38:01.944 UTC [INFO   ] [job]             Job job-9f05e398 finished with status 'completed'.
```

Automated regression suite (`python -m pytest -v`): **`15 passed, 1 warning in 10.83s`**.

---

## 11. Project Directory Structure

```text
NeuralMesh/
├── backend/
│   ├── config.py            # Environment settings & LAN token validation
│   ├── coordinator.py       # Worker lifecycle, scheduling, leases, telemetry ring buffer
│   ├── database.py          # SQLite WAL persistence & additive schema migration
│   ├── main.py              # FastAPI REST endpoints, WS feed, CSV upload/export, benchmarks
│   ├── models.py            # Pydantic request/response schemas & enums
│   ├── scheduler.py         # Round-Robin & Resource-Aware schedulers
│   └── ws_manager.py        # WebSocket broadcast manager
├── worker/
│   ├── inference.py         # CPU ONNX Runtime DistilBERT SST-2 classifier
│   ├── metrics.py           # Host & per-process psutil telemetry collector
│   └── worker.py            # Standalone worker loop with heartbeat & auto-reconnect
├── frontend/
│   └── src/
│       ├── App.jsx          # 9-view shell, single WebSocket hook, theme toggle
│       ├── api.js           # REST & WebSocket client helpers
│       └── components/      # Sidebar, TopBar, KpiCards, TelemetryCharts, TopologyGraph,
│                            # WorkersTable, JobSubmission, JobsHistory, BenchmarkPanel,
│                            # EventTimeline, SettingsView
├── benchmarks/
│   ├── run_benchmark.py
│   ├── comprehensive_benchmark.py
│   └── results/             # Recorded JSON benchmark artifacts
├── sample_data/
│   └── sentiment_samples.csv # 120 validated RFC-4180 CSV entries
├── scripts/                 # check_deps, download_model, fault_tolerance_demo, start/stop cluster
├── tests/                   # pytest suite + portable controlled_ft_test.py
├── docs/images/             # Verified dashboard screenshots
├── models/                  # Cached ONNX weights (gitignored)
├── setup.bat / start.bat / stop.bat
├── .env.example / .gitignore / requirements.txt / LICENSE
└── README.md
```

---

## 12. Technical Limitations & Future Improvements

### Current Limitations
- **Single-machine verification:** Multi-device `lan-distributed` operation has not been validated across separate physical laptops.
- **Not production-hardened:** No built-in TLS, no user authentication on dashboard/job APIs, single coordinator (no HA/consensus), and SQLite rather than a distributed broker.
- **Binary SST-2 domain shift:** The movie-review-trained model predicts `POSITIVE`/`NEGATIVE` only and can misclassify technical/DevOps terms as negative.
- **HTTP pull polling:** Workers poll `/api/worker/claim` over HTTP (`80 ms` idle interval), trading slight IPC latency for simple Windows reliability.
- **In-memory telemetry window:** Chart history holds up to `3,600` samples (1 hour) in coordinator memory and resets on restart (jobs, tasks, events, and benchmarks persist in SQLite).
- **8 GB RAM pressure:** Running 3 local worker processes alongside a browser and IDE leaves limited free RAM (~0.7–1.0 GB) on an 8 GB machine.

### Future Improvements
- Validate and benchmark `lan-distributed` mode across 2–3 separate physical machines over private Wi-Fi.
- Add optional domain-adapted or 3-class (positive/neutral/negative) ONNX sentiment models.
- Replace worker HTTP polling with persistent authenticated WebSocket task streaming.
- Add optional TLS reverse-proxy docs and dashboard authentication.
- Add GitHub Actions CI running `pytest` and `frontend` production builds.

---

## License

MIT License — see [LICENSE](LICENSE).
