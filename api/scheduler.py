from __future__ import annotations

import datetime
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable


def _cron_field_matches(expr: str, value: int) -> bool:
    expr = expr.strip()
    if expr == "*":
        return True
    for part in expr.split(","):
        part = part.strip()
        if not part:
            continue
        if part.startswith("*/"):
            step = int(part[2:])
            if step > 0 and value % step == 0:
                return True
        elif "-" in part:
            lo_s, hi_s = part.split("-", 1)
            if int(lo_s) <= value <= int(hi_s):
                return True
        else:
            if int(part) == value:
                return True
    return False


def cron_matches(cron_expr: str, dt: datetime.datetime) -> bool:
    """Match a standard 5-field cron expression: minute hour day month weekday."""
    parts = str(cron_expr or "").strip().split()
    if len(parts) != 5:
        return False
    minute_e, hour_e, day_e, month_e, weekday_e = parts
    # Convert Python weekday (Mon=0..Sun=6) to cron weekday (Sun=0..Sat=6)
    cron_weekday = (dt.weekday() + 1) % 7
    try:
        return (
            _cron_field_matches(minute_e, dt.minute)
            and _cron_field_matches(hour_e, dt.hour)
            and _cron_field_matches(day_e, dt.day)
            and _cron_field_matches(month_e, dt.month)
            and _cron_field_matches(weekday_e, cron_weekday)
        )
    except ValueError:
        return False


def sync_webhook_registry(data_dir: Path, projects: list[dict[str, Any]], normalize_path: Callable[[str], str]) -> list[dict[str, Any]]:
    """Persist active and saved webhook listeners to .chandu-studio/webhooks.json."""
    entries: list[dict[str, Any]] = []
    for wf in projects:
        for node in wf.get("nodes", []):
            if not isinstance(node, dict) or node.get("type") != "webhook":
                continue
            params = node.get("params") or node.get("data", {}).get("params", {}) or {}
            path = f"/webhook{normalize_path(str(params.get('path', '/local')))}"
            entries.append(
                {
                    "path": path,
                    "workflow_id": wf.get("id"),
                    "workflow_name": wf.get("name"),
                    "node_id": node.get("id"),
                    "active": bool(wf.get("active", False)),
                }
            )
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "webhooks.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")
    return entries


class WorkflowScheduler:
    """Lightweight background scheduler for active workflows with schedule_trigger nodes."""

    def __init__(
        self,
        get_projects_fn: Callable[[], list[dict[str, Any]]],
        run_workflow_fn: Callable[[dict[str, Any], Any, str | None], dict[str, Any]],
    ) -> None:
        self._get_projects = get_projects_fn
        self._run_workflow = run_workflow_fn
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_run: dict[str, float] = {}

    def tick(self, now: datetime.datetime | None = None) -> list[str]:
        """Evaluate all active schedule_trigger nodes once and run due workflows."""
        dt = now or datetime.datetime.now()
        ts = dt.timestamp()
        triggered: list[str] = []
        for wf in self._get_projects():
            if not wf.get("active"):
                continue
            for node in wf.get("nodes", []):
                if not isinstance(node, dict) or node.get("type") != "schedule_trigger":
                    continue
                node_id = str(node.get("id") or "schedule")
                key = f"{wf.get('id')}:{node_id}"
                params = node.get("params") or node.get("data", {}).get("params", {}) or {}
                cron_expr = str(params.get("cron", "")).strip()
                interval_raw = str(params.get("interval_seconds", "")).strip()

                due = False
                if cron_expr:
                    minute_bucket = int(ts // 60)
                    if cron_matches(cron_expr, dt) and self._last_run.get(key) != minute_bucket:
                        self._last_run[key] = minute_bucket
                        due = True
                elif interval_raw:
                    try:
                        interval = max(1.0, float(interval_raw))
                    except ValueError:
                        interval = 60.0
                    last = self._last_run.get(key, 0.0)
                    if ts - last >= interval:
                        self._last_run[key] = ts
                        due = True

                if due:
                    self._run_workflow(
                        wf,
                        {"scheduled": True, "triggered_at": dt.isoformat(), "cron": cron_expr, "interval_seconds": interval_raw},
                        node_id,
                    )
                    triggered.append(str(wf.get("id")))
        return triggered

    def start(self, poll_seconds: float = 15.0) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.wait(poll_seconds):
                try:
                    self.tick()
                except Exception:  # noqa: BLE001
                    pass

        self._thread = threading.Thread(target=_loop, name="chandu-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
