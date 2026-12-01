import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import api.app as studio_app
from api.credentials import get_credential_secret, list_credentials, resolve_secret_value, save_credential


class Phase2DataAndIntegrationsTests(unittest.TestCase):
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

    def test_encrypted_credential_vault_and_redaction(self):
        saved = save_credential(studio_app.DATA_DIR, "gh_token", "github", "ghp_super_secret_123")
        self.assertEqual(saved["name"], "gh_token")
        self.assertNotIn("secret", saved)

        raw_file = (studio_app.DATA_DIR / "credentials.json").read_text(encoding="utf-8")
        self.assertNotIn("ghp_super_secret_123", raw_file)

        listed = list_credentials(studio_app.DATA_DIR)
        self.assertEqual(len(listed), 1)
        self.assertNotIn("encrypted_data", listed[0])

        self.assertEqual(get_credential_secret(studio_app.DATA_DIR, "gh_token"), "ghp_super_secret_123")
        self.assertEqual(
            resolve_secret_value(studio_app.DATA_DIR, "Bearer {{cred.gh_token}}"),
            "Bearer ghp_super_secret_123",
        )

        # Ensure execution logs redact sensitive params
        wf = {
            "id": "wf_redact",
            "name": "Redact Test",
            "nodes": [
                {"id": "n1", "type": "noop", "label": "Noop", "params": {"api_key": "plaintext_secret"}},
            ],
            "edges": [],
        }
        res = studio_app._execute_workflow(wf)
        self.assertEqual(res["output"]["steps"][0]["params"]["api_key"], "***")

    def test_rename_keys_aggregate_and_file_read(self):
        items = [{"amt": 10, "user": "a"}, {"amt": 20, "user": "b"}, {"amt": 30, "user": "c"}]
        renamed, _ = studio_app._run_step("rename_keys", {"mapping": "amt:amount, user:name"}, items)
        self.assertEqual(renamed[0], {"amount": 10, "name": "a"})

        agg_sum, _ = studio_app._run_step("aggregate", {"operation": "sum", "field": "amount"}, renamed)
        self.assertEqual(agg_sum["result"], 60.0)

        agg_avg, _ = studio_app._run_step("aggregate", {"operation": "avg", "field": "amount"}, renamed)
        self.assertEqual(agg_avg["result"], 20.0)

        agg_cnt, _ = studio_app._run_step("aggregate", {"operation": "count"}, renamed)
        self.assertEqual(agg_cnt["result"], 3)

        studio_app._run_step("file_write", {"path": ".chandu-studio/data.json"}, renamed)
        read_res, _ = studio_app._run_step("file_read", {"path": ".chandu-studio/data.json"}, {})
        self.assertEqual(read_res["content"], renamed)

    def test_database_query_sqlite(self):
        studio_app._run_step(
            "database_query",
            {"connection": ".chandu-studio/test.db", "query": "CREATE TABLE items (id INTEGER, name TEXT)"},
            {},
        )
        studio_app._run_step(
            "database_query",
            {"connection": ".chandu-studio/test.db", "query": "INSERT INTO items VALUES (1, 'Chandu')"},
            {},
        )
        out, _ = studio_app._run_step(
            "database_query",
            {"connection": ".chandu-studio/test.db", "query": "SELECT id, name FROM items"},
            {},
        )
        self.assertEqual(out["count"], 1)
        self.assertEqual(out["rows"][0], {"id": 1, "name": "Chandu"})

    def test_integrations_mocked(self):
        class FakeResp:
            status = 200
            def read(self):
                return b'{"ok": true}'
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        save_credential(studio_app.DATA_DIR, "api_tok", "generic", "secret_tok")

        with mock.patch("urllib.request.urlopen", return_value=FakeResp()) as m_open:
            gh_out, _ = studio_app._run_step("github", {"action": "get_repo", "repo": "a/b", "credential": "api_tok"}, {})
            self.assertEqual(gh_out["status"], 200)
            req_used = m_open.call_args[0][0]
            self.assertEqual(req_used.get_header("Authorization"), "Bearer secret_tok")

            sl_out, _ = studio_app._run_step("slack", {"webhook_url": "https://hooks.slack.test/1", "message": "hi"}, {})
            self.assertEqual(sl_out["status"], 200)

            dc_out, _ = studio_app._run_step("discord", {"webhook_url": "https://discord.test/wh", "message": "hi"}, {})
            self.assertEqual(dc_out["status"], 200)

            tg_out, _ = studio_app._run_step("telegram", {"token": "123:abc", "chat_id": "99", "message": "hi"}, {})
            self.assertEqual(tg_out["status"], 200)

            no_out, _ = studio_app._run_step("notion", {"token": "ntn_1", "database_id": "db1"}, {})
            self.assertEqual(no_out["status"], 200)

            at_out, _ = studio_app._run_step("airtable", {"token": "pat_1", "base_id": "app1", "table": "Tasks"}, {})
            self.assertEqual(at_out["status"], 200)

            http_out, _ = studio_app._run_step(
                "http_request",
                {"method": "GET", "url": "https://api.test/me", "auth_type": "bearer", "credential": "api_tok"},
                {},
            )
            self.assertEqual(http_out["status"], 200)

        with mock.patch("smtplib.SMTP") as mock_smtp:
            email_out, _ = studio_app._run_step(
                "smtp_email",
                {"host": "smtp.test", "port": "587", "to": "dev@test.local", "subject": "Hi", "body": "Body"},
                {},
            )
            self.assertTrue(email_out["sent"])
            mock_smtp.assert_called_once()


if __name__ == "__main__":
    unittest.main()
