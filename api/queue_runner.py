from __future__ import annotations

import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable


class LocalJobQueue:
    """Local-first background worker queue for async workflow execution."""

    def __init__(self, get_data_dir: Callable[[], Path], max_workers: int = 4) -> None:
        self._get_data_dir = get_data_dir
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="chandu-worker")
        self._lock = threading.Lock()

    def _jobs_file(self) -> Path:
        return self._get_data_dir() / "jobs.json"

    def _read_jobs(self) -> list[dict[str, Any]]:
        jf = self._jobs_file()
        if not jf.exists():
            return []
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _write_jobs(self, jobs: list[dict[str, Any]]) -> None:
        jf = self._jobs_file()
        jf.parent.mkdir(parents=True, exist_ok=True)
        jf.write_text(json.dumps(jobs[:100], indent=2), encoding="utf-8")

    def _update_job(self, job_id: str, patch: dict[str, Any]) -> None:
        with self._lock:
            jobs = self._read_jobs()
            for item in jobs:
                if item.get("id") == job_id:
                    item.update(patch)
                    break
            self._write_jobs(jobs)

    def enqueue(
        self,
        workflow: dict[str, Any],
        run_fn: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any]:
        job = {
            "id": f"job_{uuid.uuid4().hex[:10]}",
            "workflow_id": workflow.get("id"),
            "workflow_name": workflow.get("name"),
            "status": "queued",
            "created_at": int(time.time()),
            "started_at": None,
            "finished_at": None,
            "execution_id": None,
            "error": None,
        }
        with self._lock:
            jobs = self._read_jobs()
            jobs.insert(0, job)
            self._write_jobs(jobs)

        def _worker() -> None:
            self._update_job(job["id"], {"status": "running", "started_at": int(time.time())})
            try:
                result = run_fn(workflow)
                ex = result.get("execution", {})
                self._update_job(
                    job["id"],
                    {
                        "status": ex.get("status", "success"),
                        "finished_at": int(time.time()),
                        "execution_id": ex.get("id"),
                    },
                )
            except Exception as exc:  # noqa: BLE001
                self._update_job(
                    job["id"],
                    {"status": "failed", "finished_at": int(time.time()), "error": str(exc)},
                )

        self._executor.submit(_worker)
        return job

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read_jobs()

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            return next((j for j in self._read_jobs() if j.get("id") == job_id), None)
