"""Integration tests for coordinator API, SQLite persistence, dedup, leases, CSV, and WebSocket."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app


def _build_client(tmp_path: Path, **overrides) -> TestClient:
    defaults = dict(
        host="127.0.0.1",
        port=8000,
        lan_mode=False,
        worker_token="",
        default_algorithm="round_robin",
        heartbeat_interval=1.0,
        heartbeat_timeout=0.5,
        task_lease_seconds=0.5,
        max_retries=2,
        monitor_interval=0.2,
        db_path=tmp_path / "test.db",
        model_dir=Path("models"),
    )
    defaults.update(overrides)
    app = create_app(Settings(**defaults))
    return TestClient(app)


def _register_worker(client: TestClient, wid: str, cpu: float = 15.0, ram: float = 35.0, headers=None) -> dict:
    resp = client.post(
        "/api/worker/register",
        json={
            "worker_id": wid,
            "hostname": "test-host",
            "ip_address": "127.0.0.1",
            "platform": "Windows 11",
            "logical_cores": 8,
            "total_ram_gb": 16.0,
            "cpu_percent": cpu,
            "ram_percent": ram,
            "ram_available_gb": 10.0,
            "max_concurrency": 1,
            "model_name": "test-onnx",
            "model_ready": True,
            "deployment_mode": "local-multi-process",
        },
        headers=headers or {},
    )
    assert resp.status_code == 200
    return resp.json()


def test_health_and_algorithm_switch(tmp_path: Path) -> None:
    with _build_client(tmp_path) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert h.json()["algorithm"] == "round_robin"

        r = client.post("/api/algorithm", json={"algorithm": "resource_aware"})
        assert r.status_code == 200
        assert r.json()["algorithm"] == "resource_aware"


def test_lan_mode_requires_auth_token(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="NEURALMESH_WORKER_TOKEN"):
        Settings(lan_mode=True, worker_token="").validate_security()

    with _build_client(tmp_path, lan_mode=True, worker_token="super-secret-token") as client:
        # Missing token rejected
        unauth = client.post(
            "/api/worker/register",
            json={
                "worker_id": "w1",
                "hostname": "pc",
                "logical_cores": 4,
                "total_ram_gb": 8.0,
                "cpu_percent": 10.0,
                "ram_percent": 30.0,
                "ram_available_gb": 5.0,
            },
        )
        assert unauth.status_code == 401

        # Valid token succeeds
        data = _register_worker(client, "w1", headers={"X-NeuralMesh-Token": "super-secret-token"})
        assert data["worker_id"] == "w1"


def test_duplicate_result_prevention_and_csv_roundtrip(tmp_path: Path) -> None:
    with _build_client(tmp_path) as client:
        _register_worker(client, "w1")

        # Upload CSV
        csv_content = "id,text\n1,Awesome experience overall!\n2,Terrible failure and awful support.\n"
        up = client.post(
            "/api/jobs/upload-csv",
            files={"file": ("feedback.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
            data={"job_name": "CSV Test", "algorithm": "round_robin"},
        )
        assert up.status_code == 200
        job_id = up.json()["job_id"]
        assert up.json()["total_tasks"] == 2

        # Claim task 1 and submit result twice
        claim1 = client.post("/api/worker/claim", json={"worker_id": "w1", "max_tasks": 1}).json()["tasks"]
        assert len(claim1) == 1
        t1 = claim1[0]
        res1 = client.post(
            "/api/worker/result",
            json={
                "worker_id": "w1",
                "task_id": t1["task_id"],
                "attempt": t1["attempt"],
                "success": True,
                "label": "POSITIVE",
                "confidence": 0.99,
                "scores": {"POSITIVE": 0.99, "NEGATIVE": 0.01},
                "execution_time_ms": 12.5,
            },
        ).json()
        assert res1 == {"accepted": True, "outcome": "completed"}

        dup = client.post(
            "/api/worker/result",
            json={
                "worker_id": "w1",
                "task_id": t1["task_id"],
                "attempt": t1["attempt"],
                "success": True,
                "label": "NEGATIVE",
                "confidence": 0.55,
                "execution_time_ms": 9.0,
            },
        ).json()
        assert dup == {"accepted": False, "outcome": "duplicate"}

        # Finish task 2
        claim2 = client.post("/api/worker/claim", json={"worker_id": "w1", "max_tasks": 1}).json()["tasks"]
        t2 = claim2[0]
        client.post(
            "/api/worker/result",
            json={
                "worker_id": "w1",
                "task_id": t2["task_id"],
                "attempt": t2["attempt"],
                "success": True,
                "label": "NEGATIVE",
                "confidence": 0.98,
                "scores": {"POSITIVE": 0.02, "NEGATIVE": 0.98},
                "execution_time_ms": 11.2,
            },
        )

        # Verify export CSV has original label (duplicate did not overwrite!)
        exp = client.get(f"/api/jobs/{job_id}/export")
        assert exp.status_code == 200
        assert "POSITIVE" in exp.text
        assert "NEGATIVE" in exp.text
        assert "0.9900" in exp.text


def test_csv_validation_rejects_non_csv_and_oversize(tmp_path: Path) -> None:
    with _build_client(tmp_path, max_csv_bytes=50) as client:
        bad_ext = client.post(
            "/api/jobs/upload-csv",
            files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
        )
        assert bad_ext.status_code == 400

        too_big = client.post(
            "/api/jobs/upload-csv",
            files={"file": ("big.csv", io.BytesIO(b"text\n" + b"a" * 100), "text/csv")},
        )
        assert too_big.status_code == 413


def test_heartbeat_timeout_reassignment(tmp_path: Path) -> None:
    with _build_client(tmp_path, heartbeat_timeout=0.3, task_lease_seconds=5.0, monitor_interval=0.1) as client:
        _register_worker(client, "w-dead")
        _register_worker(client, "w-alive")

        sub = client.post(
            "/api/jobs",
            json={"texts": ["First sample", "Second sample"], "algorithm": "round_robin"},
        ).json()
        job_id = sub["job_id"]

        # Only w-alive sends heartbeats; w-dead goes silent
        deadline = time.time() + 1.0
        while time.time() < deadline:
            client.post(
                "/api/worker/heartbeat",
                json={
                    "worker_id": "w-alive",
                    "cpu_percent": 15.0,
                    "ram_percent": 30.0,
                    "ram_available_gb": 10.0,
                    "active_tasks": 0,
                },
            )
            time.sleep(0.1)

        # w-dead should now be offline and its task reassigned to w-alive
        workers = {w["worker_id"]: w for w in client.get("/api/workers").json()["workers"]}
        assert workers["w-dead"]["status"] == "offline"
        assert workers["w-alive"]["status"] == "online"

        # w-alive completes both tasks
        completed_count = 0
        for _ in range(4):
            tasks = client.post("/api/worker/claim", json={"worker_id": "w-alive", "max_tasks": 2}).json()["tasks"]
            for t in tasks:
                r = client.post(
                    "/api/worker/result",
                    json={
                        "worker_id": "w-alive",
                        "task_id": t["task_id"],
                        "attempt": t["attempt"],
                        "success": True,
                        "label": "POSITIVE",
                        "confidence": 0.95,
                        "execution_time_ms": 10.0,
                    },
                ).json()
                if r["accepted"]:
                    completed_count += 1

        assert completed_count == 2
        detail = client.get(f"/api/jobs/{job_id}").json()
        assert detail["job"]["status"] == "completed"
        assert detail["job"]["completed_tasks"] == 2
        assert detail["job"]["failed_tasks"] == 0


def test_websocket_snapshot_delivery(tmp_path: Path) -> None:
    with _build_client(tmp_path) as client:
        with client.websocket_connect("/ws/dashboard") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "snapshot"
            assert "coordinator" in msg["data"]
            assert "summary" in msg["data"]
            assert "workers" in msg["data"]


def test_host_deduplicated_resource_aggregation(tmp_path: Path) -> None:
    with _build_client(tmp_path) as client:
        # Three workers on the same physical host (must NOT triple-count cores or RAM)
        for idx, (cpu, ram) in enumerate([(10.0, 40.0), (20.0, 50.0), (35.0, 62.5)], start=1):
            client.post(
                "/api/worker/register",
                json={
                    "worker_id": f"local-w{idx}",
                    "hostname": "Ganesha",
                    "ip_address": "10.0.0.5",
                    "platform": "Windows 11",
                    "logical_cores": 8,
                    "total_ram_gb": 8.0,
                    "cpu_percent": cpu,
                    "ram_percent": ram,
                    "ram_available_gb": round(8.0 * (100.0 - ram) / 100.0, 2),
                    "max_concurrency": 1,
                    "model_name": "test-onnx",
                    "model_ready": True,
                    "deployment_mode": "local-multi-process",
                },
            )
            time.sleep(0.01)

        summary = client.get("/api/state").json()["summary"]
        assert summary["online_workers"] == 3
        assert summary["unique_hosts"] == 1
        assert summary["shared_host"] is True
        assert summary["total_cores"] == 8
        assert summary["total_ram_gb"] == 8.0
        # Uses freshest sample from the shared host (local-w3)
        assert summary["avg_cpu_percent"] == 35.0
        assert summary["avg_ram_percent"] == 62.5

        # Add a second distinct host (4 cores, 16 GB RAM, 10% CPU, 25% RAM)
        client.post(
            "/api/worker/register",
            json={
                "worker_id": "remote-w1",
                "hostname": "Worker-B",
                "ip_address": "10.0.0.22",
                "platform": "Windows 11",
                "logical_cores": 4,
                "total_ram_gb": 16.0,
                "cpu_percent": 10.0,
                "ram_percent": 25.0,
                "ram_available_gb": 12.0,
                "max_concurrency": 1,
                "model_name": "test-onnx",
                "model_ready": True,
                "deployment_mode": "lan-distributed",
            },
        )
        summary2 = client.get("/api/state").json()["summary"]
        assert summary2["online_workers"] == 4
        assert summary2["unique_hosts"] == 2
        assert summary2["shared_host"] is False
        assert summary2["total_cores"] == 12
        assert summary2["total_ram_gb"] == 24.0
        # Core-weighted CPU: (35*8 + 10*4) / 12 = 26.7
        assert summary2["avg_cpu_percent"] == 26.7
        # RAM-weighted RAM: (62.5*8 + 25*16) / 24 = 37.5
        assert summary2["avg_ram_percent"] == 37.5
