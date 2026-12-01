import datetime
import json
import tempfile
import time
import unittest
from pathlib import Path

import api.app as studio_app
from api.platform_auth import (
    authenticate_user,
    create_api_token,
    delete_api_token,
    list_users,
    register_user,
    verify_api_token,
)
from api.scheduler import WorkflowScheduler, cron_matches


class Phase4PlatformTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._tmpdir.name)
        self.orig_root = studio_app.ROOT
        self.orig_data_dir = studio_app.DATA_DIR
        self.orig_wf_file = studio_app.WORKFLOW_FILE
        self.orig_exec_file = studio_app.EXECUTIONS_FILE
        self.orig_proj_file = studio_app.PROJECTS_FILE

        studio_app.ROOT = self.tmp_root
        studio_app.DATA_DIR = self.tmp_root / ".chandu-studio"
        studio_app.WORKFLOW_FILE = studio_app.DATA_DIR / "workflow.json"
        studio_app.EXECUTIONS_FILE = studio_app.DATA_DIR / "executions.json"
        studio_app.PROJECTS_FILE = studio_app.DATA_DIR / "projects.json"

    def tearDown(self):
        studio_app.ROOT = self.orig_root
        studio_app.DATA_DIR = self.orig_data_dir
        studio_app.WORKFLOW_FILE = self.orig_wf_file
        studio_app.EXECUTIONS_FILE = self.orig_exec_file
        studio_app.PROJECTS_FILE = self.orig_proj_file
        self._tmpdir.cleanup()

    def test_users_roles_and_api_tokens(self):
        owner = register_user(studio_app.DATA_DIR, "owner@chandu.local", "secret123")
        self.assertEqual(owner["role"], "owner")
        member = register_user(studio_app.DATA_DIR, "dev@chandu.local", "secret456")
        self.assertEqual(member["role"], "member")

        self.assertIsNotNone(authenticate_user(studio_app.DATA_DIR, "owner@chandu.local", "secret123"))
        self.assertIsNone(authenticate_user(studio_app.DATA_DIR, "owner@chandu.local", "wrongpass"))

        users = list_users(studio_app.DATA_DIR)
        self.assertEqual(len(users), 2)
        self.assertNotIn("password_hash", users[0])

        tok = create_api_token(studio_app.DATA_DIR, "ci-bot", role="admin")
        verified = verify_api_token(studio_app.DATA_DIR, tok["token"])
        self.assertIsNotNone(verified)
        self.assertEqual(verified["name"], "ci-bot")

        self.assertTrue(delete_api_token(studio_app.DATA_DIR, tok["id"]))
        self.assertIsNone(verify_api_token(studio_app.DATA_DIR, tok["token"]))

    def test_cron_matching_and_scheduler_tick(self):
        dt = datetime.datetime(2026, 12, 2, 9, 15)
        self.assertTrue(cron_matches("*/5 * * * *", dt))
        self.assertTrue(cron_matches("15 9 * * *", dt))
        self.assertFalse(cron_matches("0 9 * * *", dt))

        wf = {
            "id": "wf_cron",
            "name": "Cron Job",
            "active": True,
            "nodes": [
                {"id": "s1", "type": "schedule_trigger", "label": "Every 5m", "params": {"cron": "*/5 * * * *"}},
                {"id": "s2", "type": "set_data", "label": "Tag", "params": {"field": "ran", "value": "true"}},
            ],
            "edges": [{"id": "e1", "source": "s1", "target": "s2"}],
        }
        runs = []
        scheduler = WorkflowScheduler(
            get_projects_fn=lambda: [wf],
            run_workflow_fn=lambda w, initial, nid: runs.append((w["id"], initial, nid)) or {},
        )
        triggered = scheduler.tick(now=dt)
        self.assertEqual(triggered, ["wf_cron"])
        self.assertEqual(len(runs), 1)
        # Same minute bucket should not double-trigger
        self.assertEqual(scheduler.tick(now=dt), [])

    def test_webhook_persistence_and_queue_mode(self):
        wf = {
            "id": "wf_q",
            "name": "Queued Webhook Flow",
            "active": True,
            "nodes": [
                {"id": "w1", "type": "webhook", "label": "WH", "params": {"path": "/webhook/queued"}},
                {"id": "w2", "type": "set_data", "label": "Mark", "params": {"field": "ok", "value": "true"}},
            ],
            "edges": [{"id": "e1", "source": "w1", "target": "w2"}],
        }
        studio_app.create_workflow(studio_app.WorkflowUpsertRequest(workflow=wf))
        wh_file = studio_app.DATA_DIR / "webhooks.json"
        self.assertTrue(wh_file.exists())
        registry = json.loads(wh_file.read_text(encoding="utf-8"))
        self.assertEqual(registry[0]["path"], "/webhook/queued")

        enq = studio_app.enqueue_workflow("wf_q")
        job_id = enq["job"]["id"]

        # Wait briefly for background worker thread to finish
        deadline = time.time() + 5.0
        job = None
        while time.time() < deadline:
            job = studio_app.get_job(job_id)["job"]
            if job["status"] in {"success", "failed"}:
                break
            time.sleep(0.05)
        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "success")
        self.assertIsNotNone(job["execution_id"])

    def test_docker_packaging_exists(self):
        project_root = self.orig_root
        self.assertTrue((project_root / "Dockerfile").exists())
        self.assertTrue((project_root / "docker-compose.yml").exists())


if __name__ == "__main__":
    unittest.main()
