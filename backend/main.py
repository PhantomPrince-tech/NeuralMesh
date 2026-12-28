"""FastAPI application for the NeuralMesh central coordinator."""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.config import PROJECT_ROOT, Settings
from backend.coordinator import Coordinator
from backend.models import (
    AlgorithmUpdateRequest,
    SubmitJobRequest,
    TaskResultRequest,
    WorkerClaimRequest,
    WorkerDisconnectRequest,
    WorkerHeartbeatRequest,
    WorkerRegisterRequest,
)
from backend.ws_manager import DashboardWSManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("neuralmesh.api")

TEXT_COLUMN_CANDIDATES = ("text", "review", "sentence", "comment", "content", "message", "feedback", "input")


def _safe_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection when users open exported files in Excel."""
    if value is None:
        return ""
    s = str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    cfg = settings or Settings()
    cfg.validate_security()

    ws_manager = DashboardWSManager()
    coordinator = Coordinator(cfg)
    broadcaster_task: Optional[asyncio.Task[None]] = None

    async def _broadcast_loop() -> None:
        last_push = 0.0
        while True:
            try:
                now = time.time()
                dirty = coordinator.consume_dirty()
                if ws_manager.client_count > 0 and (dirty or (now - last_push) >= 1.5):
                    snapshot = coordinator.get_snapshot()
                    await ws_manager.broadcast({"type": "snapshot", "data": snapshot})
                    last_push = now
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("WebSocket broadcast error: %s", exc)
            await asyncio.sleep(0.35)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal broadcaster_task
        coordinator.start_monitor()
        broadcaster_task = asyncio.create_task(_broadcast_loop())
        logger.info(
            "NeuralMesh coordinator ready on http://%s:%d (LAN mode=%s, auth=%s)",
            cfg.effective_host(),
            cfg.port,
            cfg.lan_mode,
            "enabled" if cfg.worker_token else "disabled",
        )
        try:
            yield
        finally:
            if broadcaster_task:
                broadcaster_task.cancel()
                try:
                    await broadcaster_task
                except asyncio.CancelledError:
                    pass
            coordinator.close()

    app = FastAPI(
        title="NeuralMesh Coordinator",
        version="1.0.0",
        description="Distributed CPU AI inference coordinator with real-time monitoring, scheduling, and fault recovery.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    app.state.settings = cfg
    app.state.coordinator = coordinator
    app.state.ws_manager = ws_manager

    def verify_worker_token(x_neuralmesh_token: Optional[str] = Header(default=None)) -> None:
        if not cfg.worker_token:
            return
        if not x_neuralmesh_token or not secrets.compare_digest(x_neuralmesh_token, cfg.worker_token):
            raise HTTPException(status_code=401, detail="Invalid or missing worker authentication token.")

    # ------------------------------------------------------------------
    # Health & State
    # ------------------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        workers = coordinator.list_workers_enriched()
        online = sum(1 for w in workers if w["status"] == "online")
        model_path = cfg.model_dir / "model_quantized.onnx"
        return {
            "status": "ok",
            "service": "neuralmesh-coordinator",
            "online_workers": online,
            "total_workers": len(workers),
            "algorithm": coordinator.scheduler.algorithm,
            "lan_mode": cfg.lan_mode,
            "auth_required": bool(cfg.worker_token),
            "model_cached": model_path.exists(),
            "model_path": str(model_path.name),
            "timestamp": time.time(),
        }

    @app.get("/api/state")
    def get_state() -> dict[str, Any]:
        return coordinator.get_snapshot()

    @app.get("/api/metrics/history")
    def get_metrics_history(range_seconds: int = Query(default=300, ge=10, le=3600)) -> dict[str, Any]:
        return {
            "range_seconds": range_seconds,
            "points": coordinator.get_metrics_history(range_seconds=range_seconds),
        }

    @app.get("/api/workers")
    def get_workers() -> dict[str, Any]:
        return {"workers": coordinator.list_workers_enriched()}

    @app.get("/api/events")
    def get_events(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
        return {"events": coordinator.db.get_events(limit=limit)}

    @app.get("/api/algorithm")
    def get_algorithm() -> dict[str, Any]:
        return {"algorithm": coordinator.scheduler.algorithm}

    @app.post("/api/algorithm")
    def set_algorithm(req: AlgorithmUpdateRequest) -> dict[str, Any]:
        algo = coordinator.set_algorithm(req.algorithm.value)
        return {"algorithm": algo}

    # ------------------------------------------------------------------
    # Worker endpoints
    # ------------------------------------------------------------------

    @app.post("/api/worker/register", dependencies=[Depends(verify_worker_token)])
    def worker_register(req: WorkerRegisterRequest, request: Request) -> dict[str, Any]:
        remote_ip = request.client.host if request.client else "127.0.0.1"
        return coordinator.register_worker(req, remote_ip=remote_ip)

    @app.post("/api/worker/heartbeat", dependencies=[Depends(verify_worker_token)])
    def worker_heartbeat(req: WorkerHeartbeatRequest) -> dict[str, Any]:
        result = coordinator.record_heartbeat(req)
        if not result["known"]:
            raise HTTPException(status_code=404, detail="Worker not registered. Re-register required.")
        return result

    @app.post("/api/worker/claim", dependencies=[Depends(verify_worker_token)])
    def worker_claim(req: WorkerClaimRequest) -> dict[str, Any]:
        tasks = coordinator.claim_tasks(req.worker_id, max_tasks=req.max_tasks)
        return {"tasks": tasks}

    @app.post("/api/worker/result", dependencies=[Depends(verify_worker_token)])
    def worker_result(req: TaskResultRequest) -> dict[str, Any]:
        return coordinator.submit_result(req)

    @app.post("/api/worker/disconnect", dependencies=[Depends(verify_worker_token)])
    def worker_disconnect(req: WorkerDisconnectRequest) -> dict[str, Any]:
        return coordinator.disconnect_worker(req.worker_id, reason=req.reason)

    # ------------------------------------------------------------------
    # Jobs & CSV Upload / Download
    # ------------------------------------------------------------------

    @app.post("/api/jobs")
    def submit_job(req: SubmitJobRequest) -> dict[str, Any]:
        try:
            algo = req.algorithm.value if req.algorithm else None
            return coordinator.submit_job(
                texts=req.texts,
                job_name=req.job_name,
                algorithm=algo,
                source=req.source,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/jobs/upload-csv")
    async def upload_csv_job(
        file: UploadFile = File(...),
        job_name: Optional[str] = Form(default=None),
        algorithm: Optional[str] = Form(default=None),
        text_column: Optional[str] = Form(default=None),
    ) -> dict[str, Any]:
        filename = (file.filename or "upload.csv").strip()
        if not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=400, detail="Only .csv files are supported.")

        raw = await file.read()
        if len(raw) == 0:
            raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")
        if len(raw) > cfg.max_csv_bytes:
            mb = cfg.max_csv_bytes / (1024 * 1024)
            raise HTTPException(status_code=413, detail=f"CSV exceeds maximum allowed size of {mb:.1f} MB.")

        try:
            decoded = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.")

        reader = csv.DictReader(io.StringIO(decoded))
        if not reader.fieldnames:
            raise HTTPException(status_code=400, detail="CSV file is missing a header row.")

        headers_lower = {h.strip().lower(): h for h in reader.fieldnames if h}
        chosen_col: Optional[str] = None
        if text_column and text_column.strip().lower() in headers_lower:
            chosen_col = headers_lower[text_column.strip().lower()]
        else:
            for candidate in TEXT_COLUMN_CANDIDATES:
                if candidate in headers_lower:
                    chosen_col = headers_lower[candidate]
                    break
        if not chosen_col:
            # Fall back to first column if none matched standard names
            chosen_col = reader.fieldnames[0]

        texts: list[str] = []
        for idx, row in enumerate(reader):
            if idx >= cfg.max_csv_rows:
                raise HTTPException(
                    status_code=400,
                    detail=f"CSV exceeds maximum row limit of {cfg.max_csv_rows} rows.",
                )
            val = (row.get(chosen_col) or "").strip()
            if val:
                texts.append(val)

        if not texts:
            raise HTTPException(
                status_code=400,
                detail=f"No non-empty text entries found in column '{chosen_col}'.",
            )

        algo_value: Optional[str] = algorithm.strip() if algorithm and algorithm.strip() else None
        try:
            result = coordinator.submit_job(
                texts=texts,
                job_name=job_name or f"CSV: {Path(filename).name}",
                algorithm=algo_value,
                source="csv_upload",
            )
            result["text_column"] = chosen_col
            result["filename"] = Path(filename).name
            return result
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/jobs")
    def list_jobs(limit: int = Query(default=30, ge=1, le=200)) -> dict[str, Any]:
        return {"jobs": coordinator.db.get_job_summaries(limit=limit)}

    @app.get("/api/jobs/{job_id}")
    def get_job_detail(
        job_id: str,
        limit: int = Query(default=500, ge=1, le=5000),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        job = coordinator.db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        summaries = [j for j in coordinator.db.get_job_summaries(limit=200) if j["job_id"] == job_id]
        tasks = coordinator.db.get_job_tasks(job_id, limit=limit, offset=offset)
        return {
            "job": summaries[0] if summaries else job,
            "tasks": tasks,
        }

    @app.get("/api/jobs/{job_id}/export")
    def export_job_csv(job_id: str) -> StreamingResponse:
        job = coordinator.db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        tasks = coordinator.db.get_job_tasks(job_id, limit=cfg.max_csv_rows)

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "task_id",
                "seq_index",
                "text",
                "state",
                "label",
                "confidence",
                "execution_time_ms",
                "worker_id",
                "attempts",
                "error",
            ]
        )
        for t in tasks:
            writer.writerow(
                [
                    t["task_id"],
                    t["seq_index"],
                    _safe_csv_cell(t["text"]),
                    t["state"],
                    t.get("label") or "",
                    f"{t['confidence']:.4f}" if t.get("confidence") is not None else "",
                    f"{t['execution_time_ms']:.2f}" if t.get("execution_time_ms") is not None else "",
                    t.get("worker_id") or "",
                    t.get("attempts", 0),
                    _safe_csv_cell(t.get("error") or ""),
                ]
            )
        output.seek(0)
        headers = {"Content-Disposition": f'attachment; filename="neuralmesh_{job_id}_results.csv"'}
        return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers=headers)

    @app.get("/api/sample-dataset")
    def get_sample_dataset_info() -> dict[str, Any]:
        sample_path = PROJECT_ROOT / "sample_data" / "sentiment_samples.csv"
        if not sample_path.exists():
            return {"exists": False, "rows": 0, "preview": []}
        rows: list[str] = []
        with sample_path.open("r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                txt = (row.get("text") or "").strip()
                if txt:
                    rows.append(txt)
        return {"exists": True, "rows": len(rows), "preview": rows[:5]}

    @app.post("/api/sample-dataset/submit")
    def submit_sample_dataset(
        limit: int = Query(default=60, ge=5, le=500),
        algorithm: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        sample_path = PROJECT_ROOT / "sample_data" / "sentiment_samples.csv"
        if not sample_path.exists():
            raise HTTPException(status_code=404, detail="sample_data/sentiment_samples.csv not found.")
        texts: list[str] = []
        with sample_path.open("r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                txt = (row.get("text") or "").strip()
                if txt:
                    texts.append(txt)
                if len(texts) >= limit:
                    break
        if not texts:
            raise HTTPException(status_code=400, detail="Sample dataset is empty.")
        return coordinator.submit_job(
            texts=texts,
            job_name=f"Sample Dataset ({len(texts)} entries)",
            algorithm=algorithm,
            source="sample_dataset",
        )

    # ------------------------------------------------------------------
    # Benchmarks
    # ------------------------------------------------------------------

    @app.get("/api/benchmarks")
    def list_benchmarks(limit: int = Query(default=10, ge=1, le=50)) -> dict[str, Any]:
        return {"benchmarks": coordinator.db.list_benchmarks(limit=limit)}

    @app.post("/api/benchmarks/record")
    def record_benchmark(payload: dict[str, Any]) -> dict[str, Any]:
        saved = coordinator.db.save_benchmark(
            dataset_name=str(payload.get("dataset_name", "sentiment_samples.csv")),
            dataset_size=int(payload.get("dataset_size", 0)),
            model_name=str(payload.get("model_name", "distilbert-sst2-onnx-int8")),
            environment=payload.get("environment") or {},
            results=payload.get("results") or [],
        )
        coordinator._emit_event(
            "info",
            "benchmark",
            f"Recorded real benchmark run (#{saved['id']}) on {saved['dataset_size']} texts.",
            {"benchmark_id": saved["id"]},
        )
        return saved

    @app.post("/api/benchmarks/run")
    async def run_live_benchmark(
        dataset_size: int = Query(default=30, ge=10, le=120),
        trials: int = Query(default=1, ge=1, le=3),
    ) -> dict[str, Any]:
        """Run a real sequential benchmark comparing Round-Robin and Resource-Aware scheduling."""
        online = [w for w in coordinator.list_workers_enriched() if w["status"] == "online"]
        if not online:
            raise HTTPException(
                status_code=400,
                detail="No online workers connected. Start at least one worker before running a benchmark.",
            )
        sample_path = PROJECT_ROOT / "sample_data" / "sentiment_samples.csv"
        if not sample_path.exists():
            raise HTTPException(status_code=404, detail="Sample dataset not found.")

        texts: list[str] = []
        with sample_path.open("r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                txt = (row.get("text") or "").strip()
                if txt:
                    texts.append(txt)
                if len(texts) >= dataset_size:
                    break

        modes = ["round_robin", "resource_aware"]
        results: list[dict[str, Any]] = []
        baseline_time: Optional[float] = None

        # Warm up model pipeline before timing
        warmup = coordinator.submit_job(
            texts[: min(len(texts), max(2, len(online)))],
            job_name="Benchmark Warmup",
            algorithm="round_robin",
            source="benchmark_warmup",
        )
        await _wait_for_job(coordinator, warmup["job_id"], timeout=60.0)

        for algo in modes:
            trial_times: list[float] = []
            trial_tps: list[float] = []
            trial_avg_lat: list[float] = []
            trial_p95_lat: list[float] = []
            trial_failed = 0
            trial_completed = 0
            agg_dist: dict[str, int] = {}

            for trial_idx in range(1, trials + 1):
                sub = coordinator.submit_job(
                    texts,
                    job_name=f"Benchmark ({algo}, {len(online)}w, T{trial_idx}/{trials})",
                    algorithm=algo,
                    source="benchmark",
                )
                summary = await _wait_for_job(coordinator, sub["job_id"], timeout=180.0)
                elapsed = float(summary.get("elapsed_seconds") or 0.001)
                trial_times.append(elapsed)
                trial_tps.append(float(summary.get("throughput_tps") or 0.0))
                if summary.get("avg_latency_ms") is not None:
                    trial_avg_lat.append(float(summary["avg_latency_ms"]))
                if summary.get("p95_latency_ms") is not None:
                    trial_p95_lat.append(float(summary["p95_latency_ms"]))
                trial_failed += int(summary.get("failed_tasks", 0))
                trial_completed += int(summary.get("completed_tasks", 0))
                for wid, cnt in (summary.get("worker_distribution") or {}).items():
                    agg_dist[wid] = agg_dist.get(wid, 0) + int(cnt)

            mean_time = sum(trial_times) / len(trial_times)
            mean_tps = sum(trial_tps) / len(trial_tps)
            mean_lat = sum(trial_avg_lat) / len(trial_avg_lat) if trial_avg_lat else 0.0
            mean_p95 = sum(trial_p95_lat) / len(trial_p95_lat) if trial_p95_lat else 0.0
            if baseline_time is None:
                baseline_time = mean_time
            post_online = [w for w in coordinator.list_workers_enriched() if w["status"] == "online"]
            host_m = coordinator._compute_host_metrics(post_online)
            results.append(
                {
                    "label": f"{len(online)} Worker(s) — {algo.replace('_', ' ').title()}",
                    "workers": len(online),
                    "algorithm": algo,
                    "trials": trials,
                    "dataset_size": len(texts),
                    "total_time_s": round(mean_time, 3),
                    "throughput_tps": round(mean_tps, 2),
                    "avg_latency_ms": round(mean_lat, 2),
                    "p95_latency_ms": round(mean_p95, 2),
                    "failed_tasks": trial_failed,
                    "avg_cpu_percent": host_m["avg_cpu_percent"],
                    "avg_ram_percent": host_m["avg_ram_percent"],
                    "speedup_ratio": round(baseline_time / mean_time, 3) if mean_time > 0 else 0.0,
                    "completion_rate": round(100.0 * trial_completed / max(1, len(texts) * trials), 1),
                    "worker_distribution": agg_dist,
                }
            )

        host_env = coordinator._compute_host_metrics(online)
        env_info = {
            "online_workers": len(online),
            "unique_hosts": host_env["unique_hosts"],
            "shared_physical_cpu": host_env["shared_host"],
            "total_logical_cores": host_env["total_cores"],
            "trials": trials,
            "note": f"Sequential warmed-up comparison ({trials} trial(s) per scheduler) across {len(online)} active worker(s) on {host_env['unique_hosts']} host(s).",
        }
        saved = coordinator.db.save_benchmark(
            dataset_name="sentiment_samples.csv",
            dataset_size=len(texts),
            model_name=online[0]["model_name"],
            environment=env_info,
            results=results,
        )
        coordinator._emit_event(
            "info",
            "benchmark",
            f"Completed live benchmark (#{saved['id']}) comparing {', '.join(modes)} ({trials} trial(s)) on {len(online)} worker(s).",
            {"benchmark_id": saved["id"]},
        )
        return saved

    # ------------------------------------------------------------------
    # WebSocket Dashboard Feed
    # ------------------------------------------------------------------

    @app.websocket("/ws/dashboard")
    async def websocket_dashboard(websocket: WebSocket) -> None:
        await ws_manager.connect(websocket)
        try:
            # Send immediate initial snapshot
            await websocket.send_json({"type": "snapshot", "data": coordinator.get_snapshot()})
            while True:
                # Keep socket open and allow ping/pong or refresh requests
                msg = await websocket.receive_text()
                if msg == "refresh":
                    await websocket.send_json({"type": "snapshot", "data": coordinator.get_snapshot()})
        except WebSocketDisconnect:
            await ws_manager.disconnect(websocket)
        except Exception:
            await ws_manager.disconnect(websocket)

    # ------------------------------------------------------------------
    # Serve built frontend in production mode (if frontend/dist exists)
    # ------------------------------------------------------------------

    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path.startswith("ws/"):
                raise HTTPException(status_code=404, detail="Endpoint not found.")
            candidate = dist_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


async def _wait_for_job(coordinator: Coordinator, job_id: str, timeout: float = 120.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        summaries = coordinator.db.get_job_summaries(limit=100)
        for s in summaries:
            if s["job_id"] == job_id and s["status"] in {"completed", "completed_with_errors", "failed"}:
                return s
        await asyncio.sleep(0.15)
    raise HTTPException(status_code=504, detail=f"Benchmark job {job_id} timed out after {timeout}s.")


app = create_app()
