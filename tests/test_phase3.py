import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import api.app as studio_app


class Phase3AgenticAndRagTests(unittest.TestCase):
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

    def test_memory_append_get_window_and_clear(self):
        studio_app._run_step("memory", {"session_id": "s1", "action": "append", "role": "user", "content": "Hello", "window": "2"}, {})
        studio_app._run_step("memory", {"session_id": "s1", "action": "append", "role": "assistant", "content": "Hi there", "window": "2"}, {})
        res, _ = studio_app._run_step("memory", {"session_id": "s1", "action": "append", "role": "user", "content": "How are you?", "window": "2"}, {})
        self.assertEqual(res["count"], 2)
        self.assertIn("assistant: Hi there", res["transcript"])
        self.assertIn("user: How are you?", res["transcript"])

        cleared, _ = studio_app._run_step("memory", {"session_id": "s1", "action": "clear"}, {})
        self.assertEqual(cleared["messages"], [])

    def test_rag_pipeline_load_split_store_retrieve(self):
        doc_path = self.tmp_root / "guide.md"
        doc_path.write_text(
            "Chandu Studio is a local-first workflow automation platform. "
            "It runs FastAPI on port 8001 and supports webhooks and branching.\n\n"
            "Bananas and apples are delicious tropical and orchard fruits.",
            encoding="utf-8",
        )

        wf_ingest = {
            "id": "wf_rag_ingest",
            "name": "RAG Ingest",
            "nodes": [
                {"id": "d", "type": "document_loader", "label": "Load Guide", "params": {"source": "guide.md"}},
                {"id": "s", "type": "text_splitter", "label": "Split", "params": {"chunk_size": "110", "chunk_overlap": "10"}},
                {"id": "v", "type": "vector_store", "label": "Store", "params": {"collection": "docs", "action": "upsert", "embedding_provider": "local"}},
            ],
            "edges": [
                {"id": "e1", "source": "d", "target": "s"},
                {"id": "e2", "source": "s", "target": "v"},
            ],
        }
        res_ingest = studio_app._execute_workflow(wf_ingest)
        self.assertEqual(res_ingest["execution"]["status"], "success")
        self.assertGreaterEqual(res_ingest["output"]["final"]["added"], 2)

        ret, _ = studio_app._run_step(
            "retrieval",
            {"collection": "docs", "query": "What port does FastAPI run on in Chandu Studio?", "top_k": "1", "embedding_provider": "local"},
            {},
        )
        self.assertEqual(len(ret["matches"]), 1)
        self.assertIn("8001", ret["matches"][0]["text"])

    def test_ai_agent_react_loop_with_tools_and_memory(self):
        # Seed knowledge base
        studio_app._run_step(
            "vector_store",
            {"collection": "kb", "action": "upsert", "embedding_provider": "local"},
            {"text": "The launch code for Chandu Studio is ALPHA-42."},
        )

        # Simulate a 3-step ReAct LLM: tool 1 (calculator) -> tool 2 (search_knowledge) -> final answer
        responses = [
            {"reply": json.dumps({"thought": "Calculate 21 * 2", "action": "calculator", "action_input": "21 * 2"})},
            {"reply": json.dumps({"thought": "Check knowledge base", "action": "search_knowledge", "action_input": "launch code"})},
            {"reply": json.dumps({"thought": "Now I have both answers", "action": "final", "action_input": "42 and ALPHA-42"})},
        ]

        with mock.patch.object(studio_app, "_chat_with_provider", side_effect=responses) as mock_chat:
            out, msg = studio_app._run_step(
                "ai_agent",
                {
                    "provider": "ollama",
                    "model": "llama3.2",
                    "goal": "Compute 21*2 and find the launch code",
                    "tools": "calculator,search_knowledge",
                    "max_steps": "5",
                    "session_id": "agent_sess",
                    "collection": "kb",
                },
                {},
            )
            self.assertEqual(mock_chat.call_count, 3)
            self.assertEqual(out["steps_taken"], 3)
            self.assertEqual(out["answer"], "42 and ALPHA-42")
            self.assertEqual(out["trace"][0]["observation"], "42")
            self.assertIn("ALPHA-42", out["trace"][1]["observation"])
            self.assertIn("3 step(s)", msg)

        # Verify session memory saved the conversation
        mem, _ = studio_app._run_step("memory", {"session_id": "agent_sess", "action": "get"}, {})
        self.assertEqual(mem["count"], 2)
        self.assertIn("42 and ALPHA-42", mem["transcript"])


if __name__ == "__main__":
    unittest.main()
