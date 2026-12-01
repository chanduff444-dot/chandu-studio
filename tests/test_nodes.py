import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import api.app as studio_app


class NodeRunnerAndEngineTests(unittest.TestCase):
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

    def test_manual_trigger_and_noop(self):
        out, msg = studio_app._run_step("manual_trigger", {"label": "Go"}, {"a": 1})
        self.assertTrue(out["triggered"])
        self.assertEqual(out["input"], {"a": 1})
        self.assertEqual(msg, "Trigger fired")

        out2, _ = studio_app._run_step("noop", {}, out)
        self.assertEqual(out2, out)

    def test_transform_and_code_and_set_data(self):
        out, _ = studio_app._run_step("set_data", {"field": "count", "value": "5"}, {"name": "demo"})
        self.assertEqual(out, {"name": "demo", "count": 5})

        out2, _ = studio_app._run_step("transform", {"expression": "input['count'] * 2"}, out)
        self.assertEqual(out2, 10)

        out3, _ = studio_app._run_step("code", {"expression": "{'doubled': input}"}, out2)
        self.assertEqual(out3, {"doubled": 10})

    def test_filter_sort_limit(self):
        items = [{"id": 3, "ok": True}, {"id": 1, "ok": False}, {"id": 2, "ok": True}, {"id": 4, "ok": True}]
        filtered, _ = studio_app._run_step("filter_items", {"condition": "input['ok']"}, items)
        self.assertEqual(len(filtered), 3)

        sorted_items, _ = studio_app._run_step("sort_items", {"field": "id", "reverse": "false"}, filtered)
        self.assertEqual([i["id"] for i in sorted_items], [2, 3, 4])

        limited, _ = studio_app._run_step("limit_items", {"count": "2"}, sorted_items)
        self.assertEqual([i["id"] for i in limited], [2, 3])

    def test_wait_and_stop_error_and_file_write(self):
        out, msg = studio_app._run_step("wait", {"seconds": "0.01"}, {"hello": "world"})
        self.assertEqual(out, {"hello": "world"})
        self.assertIn("Waited", msg)

        with self.assertRaises(RuntimeError):
            studio_app._run_step("stop_error", {"message": "Boom"}, {})

        written, _ = studio_app._run_step("file_write", {"path": ".chandu-studio/out.json"}, {"saved": True})
        self.assertTrue(written["written"])
        saved_json = json.loads((self.tmp_root / ".chandu-studio" / "out.json").read_text(encoding="utf-8"))
        self.assertEqual(saved_json, {"saved": True})

    def test_if_condition_true_and_false_branching(self):
        def make_wf(cond):
            return {
                "id": "wf_if",
                "name": "IF Branch Test",
                "nodes": [
                    {"id": "t", "type": "manual_trigger", "label": "Start", "params": {}},
                    {"id": "c", "type": "condition", "label": "Check", "params": {"condition": cond}},
                    {"id": "y", "type": "set_data", "label": "Yes", "params": {"field": "branch", "value": "yes"}},
                    {"id": "n", "type": "set_data", "label": "No", "params": {"field": "branch", "value": "no"}},
                ],
                "edges": [
                    {"id": "e1", "source": "t", "target": "c"},
                    {"id": "e2", "source": "c", "target": "y", "branch": "true"},
                    {"id": "e3", "source": "c", "target": "n", "branch": "false"},
                ],
            }

        res_true = studio_app._execute_workflow(make_wf("true"))
        ran_true = [s["node_id"] for s in res_true["output"]["steps"]]
        self.assertEqual(ran_true, ["t", "c", "y"])
        self.assertIn("input", res_true["output"]["steps"][1])
        self.assertEqual(res_true["output"]["final"]["branch"], "yes")

        res_false = studio_app._execute_workflow(make_wf("false"))
        ran_false = [s["node_id"] for s in res_false["output"]["steps"]]
        self.assertEqual(ran_false, ["t", "c", "n"])
        self.assertEqual(res_false["output"]["final"]["branch"], "no")

    def test_switch_routing(self):
        wf = {
            "id": "wf_sw",
            "name": "Switch Test",
            "nodes": [
                {"id": "s", "type": "switch", "label": "Route", "params": {"value": "input['tier']", "cases": "gold,silver"}},
                {"id": "g", "type": "set_data", "label": "Gold", "params": {"field": "discount", "value": "20"}},
                {"id": "v", "type": "set_data", "label": "Silver", "params": {"field": "discount", "value": "10"}},
            ],
            "edges": [
                {"id": "e1", "source": "s", "target": "g", "branch": "gold"},
                {"id": "e2", "source": "s", "target": "v", "branch": "silver"},
            ],
        }
        res = studio_app._execute_workflow(wf, initial_input={"tier": "silver"})
        ran = [s["node_id"] for s in res["output"]["steps"]]
        self.assertEqual(ran, ["s", "v"])
        self.assertEqual(res["output"]["final"]["discount"], 10)

    def test_merge_node_combines_parallel_branches(self):
        wf = {
            "id": "wf_merge",
            "name": "Merge Test",
            "nodes": [
                {"id": "t", "type": "manual_trigger", "label": "Start", "params": {}},
                {"id": "a", "type": "set_data", "label": "Branch A", "params": {"field": "from_a", "value": "alpha"}},
                {"id": "b", "type": "set_data", "label": "Branch B", "params": {"field": "from_b", "value": "beta"}},
                {"id": "m", "type": "merge", "label": "Merge", "params": {"mode": "combine"}},
            ],
            "edges": [
                {"id": "e1", "source": "t", "target": "a"},
                {"id": "e2", "source": "t", "target": "b"},
                {"id": "e3", "source": "a", "target": "m"},
                {"id": "e4", "source": "b", "target": "m"},
            ],
        }
        res = studio_app._execute_workflow(wf)
        self.assertEqual(res["execution"]["status"], "success")
        final = res["output"]["final"]
        self.assertEqual(final["from_a"], "alpha")
        self.assertEqual(final["from_b"], "beta")

    def test_http_request_mocked(self):
        class FakeResp:
            status = 200
            def read(self):
                return b'{"ok": true}'
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        with mock.patch("urllib.request.urlopen", return_value=FakeResp()):
            out, msg = studio_app._run_step("http_request", {"method": "GET", "url": "https://example.test/api"}, {})
            self.assertEqual(out["status"], 200)
            self.assertEqual(out["body"], {"ok": True})
            self.assertEqual(msg, "HTTP request completed")

    def test_workflow_crud_and_activate_deactivate(self):
        created = studio_app.create_workflow(
            studio_app.WorkflowUpsertRequest(workflow={"name": "CRUD Flow", "nodes": [], "edges": []})
        )
        wf_id = created["workflow"]["id"]
        self.assertFalse(created["workflow"]["active"])

        act = studio_app.activate_workflow(wf_id)
        self.assertTrue(act["workflow"]["active"])

        deact = studio_app.deactivate_workflow(wf_id)
        self.assertFalse(deact["workflow"]["active"])

        deleted = studio_app.delete_workflow(wf_id)
        self.assertTrue(deleted["ok"])
        self.assertEqual(deleted["projects"], [])


if __name__ == "__main__":
    unittest.main()
