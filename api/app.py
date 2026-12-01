from __future__ import annotations

import base64
import json
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from api.agentic import (
    run_ai_agent,
    run_document_loader,
    run_memory,
    run_retrieval,
    run_text_splitter,
    run_vector_store,
)
from api.credentials import (
    delete_credential,
    list_credentials,
    redact_params,
    resolve_secret_value,
    save_credential,
)
from api.integrations import (
    run_airtable,
    run_database_query,
    run_discord,
    run_github,
    run_notion,
    run_slack,
    run_smtp_email,
    run_telegram,
)
from api.platform_auth import (
    auth_required,
    authenticate_user,
    create_api_token,
    delete_api_token,
    list_api_tokens,
    list_users,
    register_user,
    verify_api_token,
)
from api.queue_runner import LocalJobQueue
from api.scheduler import WorkflowScheduler, sync_webhook_registry


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / ".chandu-studio"
WORKFLOW_FILE = DATA_DIR / "workflow.json"
EXECUTIONS_FILE = DATA_DIR / "executions.json"
PROJECTS_FILE = DATA_DIR / "projects.json"


class WorkflowRequest(BaseModel):
    workflow: Any = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str
    llm: str = "local"
    provider: str = "local"
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None


class ProjectsRequest(BaseModel):
    projects: list[dict[str, Any]] = Field(default_factory=list)
    activeProjectId: str | None = None


class ImportProjectRequest(BaseModel):
    project: dict[str, Any]


class WorkflowUpsertRequest(BaseModel):
    workflow: dict[str, Any]


class CredentialCreateRequest(BaseModel):
    name: str
    provider: str = "generic"
    secret: str


class AuthRegisterRequest(BaseModel):
    email: str
    password: str
    role: str | None = None


class AuthLoginRequest(BaseModel):
    email: str
    password: str


class TokenCreateRequest(BaseModel):
    name: str = "api-token"
    role: str = "admin"


app = FastAPI(title="Chandu Studio Local API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


NODE_CATALOG = [
    {
        "id": "manual_trigger",
        "name": "Manual Trigger",
        "category": "Trigger",
        "description": "Start a workflow manually from the desktop app.",
        "params": {"label": "Start"},
    },
    {
        "id": "webhook",
        "name": "Webhook",
        "category": "Trigger",
        "description": "Triggers workflow on an incoming HTTP request at /webhook/<path>.",
        "params": {"path": "/webhook/local"},
    },
    {
        "id": "schedule_trigger",
        "name": "Schedule / Cron",
        "category": "Trigger",
        "description": "Automatically run an active workflow on a 5-field cron or interval.",
        "params": {"cron": "*/5 * * * *", "interval_seconds": ""},
    },
    {
        "id": "llm_chat",
        "name": "AI Chat",
        "category": "AI",
        "description": "Send text to local Ollama or an OpenAI-compatible API.",
        "params": {
            "provider": "ollama",
            "model": "llama3.2",
            "base_url": "http://127.0.0.1:11434",
            "prompt": "{{input}}",
        },
    },
    {
        "id": "ai_agent",
        "name": "AI Agent (ReAct)",
        "category": "AI",
        "description": "Autonomous ReAct agent loop with tool calling, memory, and step logs.",
        "params": {
            "provider": "ollama",
            "model": "llama3.2",
            "base_url": "http://127.0.0.1:11434",
            "credential": "",
            "api_key": "",
            "goal": "{{input}}",
            "tools": "calculator,search_knowledge,read_file,current_time",
            "max_steps": "5",
            "session_id": "",
            "collection": "default",
        },
    },
    {
        "id": "memory",
        "name": "Memory",
        "category": "AI",
        "description": "Store, retrieve, or clear session conversation memory.",
        "params": {"session_id": "default", "action": "append", "role": "user", "content": "{{input}}", "window": "20"},
    },
    {
        "id": "document_loader",
        "name": "Document Loader",
        "category": "AI",
        "description": "Load a local workspace file or web URL as text for RAG.",
        "params": {"source": "README.md"},
    },
    {
        "id": "text_splitter",
        "name": "Text Splitter",
        "category": "AI",
        "description": "Split document text into overlapping chunks for embeddings.",
        "params": {"chunk_size": "500", "chunk_overlap": "50"},
    },
    {
        "id": "vector_store",
        "name": "Vector Store",
        "category": "AI",
        "description": "Embed and store chunks in a local persistent vector collection.",
        "params": {
            "collection": "default",
            "action": "upsert",
            "embedding_provider": "local",
            "embedding_model": "",
            "base_url": "",
            "credential": "",
            "api_key": "",
        },
    },
    {
        "id": "retrieval",
        "name": "Retrieval",
        "category": "AI",
        "description": "Search a local vector collection and return top-K relevant context.",
        "params": {
            "collection": "default",
            "query": "{{input}}",
            "top_k": "3",
            "embedding_provider": "local",
            "embedding_model": "",
            "base_url": "",
            "credential": "",
            "api_key": "",
        },
    },
    {
        "id": "http_request",
        "name": "HTTP Request",
        "category": "Action",
        "description": "Make a real outbound API call and pass the response forward.",
        "params": {"method": "GET", "url": "https://httpbin.org/json", "body": ""},
    },
    {
        "id": "transform",
        "name": "Transform Data",
        "category": "Logic",
        "description": "Extract or reshape data using a small safe expression.",
        "params": {"expression": "input"},
    },
    {
        "id": "condition",
        "name": "IF Condition",
        "category": "Logic",
        "description": "Continue only when a condition evaluates to true.",
        "params": {"condition": "true"},
    },
    {
        "id": "switch",
        "name": "Switch",
        "category": "Logic",
        "description": "Evaluate a value and pass it forward with the selected branch.",
        "params": {"value": "input", "cases": "default"},
    },
    {
        "id": "merge",
        "name": "Merge",
        "category": "Logic",
        "description": "Combine data from one or more incoming branches.",
        "params": {"mode": "combine"},
    },
    {
        "id": "wait",
        "name": "Wait",
        "category": "Logic",
        "description": "Pause workflow execution for a number of seconds.",
        "params": {"seconds": "1"},
    },
    {
        "id": "noop",
        "name": "No Operation",
        "category": "Logic",
        "description": "Pass data through without changing it.",
        "params": {},
    },
    {
        "id": "stop_error",
        "name": "Stop And Error",
        "category": "Logic",
        "description": "Stop the workflow with a custom error message.",
        "params": {"message": "Workflow stopped"},
    },
    {
        "id": "set_data",
        "name": "Set Data",
        "category": "Transform",
        "description": "Set or overwrite one field on the current JSON object.",
        "params": {"field": "value", "value": "hello"},
    },
    {
        "id": "filter_items",
        "name": "Filter Items",
        "category": "Transform",
        "description": "Keep list items matching a safe expression.",
        "params": {"condition": "true"},
    },
    {
        "id": "sort_items",
        "name": "Sort Items",
        "category": "Transform",
        "description": "Sort a list of JSON objects by field.",
        "params": {"field": "id", "reverse": "false"},
    },
    {
        "id": "limit_items",
        "name": "Limit Items",
        "category": "Transform",
        "description": "Keep only the first N list items.",
        "params": {"count": "10"},
    },
    {
        "id": "code",
        "name": "Code",
        "category": "Transform",
        "description": "Run a small safe Python expression against input.",
        "params": {"expression": "input"},
    },
    {
        "id": "file_write",
        "name": "Write File",
        "category": "Action",
        "description": "Save workflow output to a local file path.",
        "params": {"path": ".chandu-studio/output.json"},
    },
    {
        "id": "file_read",
        "name": "Read File",
        "category": "Action",
        "description": "Read a local JSON or text file from the workspace.",
        "params": {"path": ".chandu-studio/output.json"},
    },
    {
        "id": "rename_keys",
        "name": "Rename Keys",
        "category": "Transform",
        "description": "Rename fields on a JSON object or array of objects (old:new, ...).",
        "params": {"mapping": "old_key:new_key"},
    },
    {
        "id": "aggregate",
        "name": "Aggregate",
        "category": "Transform",
        "description": "Summarize a list of items with count, sum, avg, min, or max.",
        "params": {"operation": "count", "field": ""},
    },
    {
        "id": "github",
        "name": "GitHub",
        "category": "Action",
        "description": "Get repo info, list issues, or create an issue on GitHub.",
        "params": {"action": "get_repo", "repo": "owner/name", "title": "", "body": "", "credential": "", "token": ""},
    },
    {
        "id": "slack",
        "name": "Slack",
        "category": "Action",
        "description": "Send a message to Slack via webhook URL or bot token.",
        "params": {"webhook_url": "", "channel": "", "message": "{{input}}", "credential": "", "token": ""},
    },
    {
        "id": "discord",
        "name": "Discord",
        "category": "Action",
        "description": "Send a message to a Discord channel via webhook URL.",
        "params": {"webhook_url": "", "message": "{{input}}", "credential": ""},
    },
    {
        "id": "telegram",
        "name": "Telegram",
        "category": "Action",
        "description": "Send a message via a Telegram bot.",
        "params": {"chat_id": "", "message": "{{input}}", "credential": "", "token": ""},
    },
    {
        "id": "smtp_email",
        "name": "Send Email (SMTP)",
        "category": "Action",
        "description": "Send an email via SMTP using stored or inline credentials.",
        "params": {"host": "smtp.gmail.com", "port": "587", "username": "", "password": "", "credential": "", "to": "", "subject": "Chandu Studio", "body": "{{input}}"},
    },
    {
        "id": "notion",
        "name": "Notion",
        "category": "Action",
        "description": "Query a Notion database or create a page.",
        "params": {"action": "query_database", "database_id": "", "title": "", "credential": "", "token": ""},
    },
    {
        "id": "airtable",
        "name": "Airtable",
        "category": "Action",
        "description": "List or create records in an Airtable base.",
        "params": {"action": "list_records", "base_id": "", "table": "", "fields": "{}", "credential": "", "token": ""},
    },
    {
        "id": "database_query",
        "name": "Database Query (SQL)",
        "category": "Action",
        "description": "Run a SQL query against local SQLite or PostgreSQL.",
        "params": {"connection": ".chandu-studio/local.db", "query": "SELECT 1 AS ok"},
    },
]


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return fallback


def _write_json(path: Path, payload: Any) -> None:
    _ensure_data_dir()
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _workspace_payload() -> dict[str, Any]:
    return _read_json(PROJECTS_FILE, {"projects": [], "activeProjectId": None})


def _save_workspace(payload: dict[str, Any]) -> None:
    _write_json(PROJECTS_FILE, payload)
    sync_webhook_registry(DATA_DIR, payload.get("projects", []), _normalize_webhook_path)


def _download_response(filename: str, payload: Any) -> JSONResponse:
    response = JSONResponse(payload)
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _normalize_steps(workflow: Any) -> list[dict[str, Any]]:
    if isinstance(workflow, dict):
        nodes = workflow.get("nodes", [])
        indexed_edges = workflow.get("edges", [])
        incoming = {edge.get("target") for edge in indexed_edges if isinstance(edge, dict)}
        ordered_nodes = []
        starters = [node for node in nodes if node.get("id") not in incoming]
        queue = starters or nodes[:1]
        seen: set[str] = set()

        while queue:
            node = queue.pop(0)
            node_id = node.get("id")
            if not node_id or node_id in seen:
                continue
            seen.add(node_id)
            ordered_nodes.append(node)
            for edge in indexed_edges:
                if edge.get("source") == node_id:
                    target = next((item for item in nodes if item.get("id") == edge.get("target")), None)
                    if target:
                        queue.append(target)

        ordered_nodes.extend([node for node in nodes if node.get("id") not in seen])
        return [
            {
                "agent": node.get("type") or node.get("id") or "unknown",
                "label": node.get("label") or node.get("data", {}).get("label") or node.get("id") or "Step",
                "params": node.get("params") or node.get("data", {}).get("params", {}),
            }
            for node in ordered_nodes
        ]
    if isinstance(workflow, list):
        return [
            {
                "agent": item.get("agent", "unknown"),
                "label": item.get("agent", "Step"),
                "params": item.get("params", {}),
            }
            for item in workflow
            if isinstance(item, dict)
        ]
    return []


def _safe_eval(expression: str, value: Any) -> Any:
    expression = expression.strip()
    if not expression or expression == "input":
        return value
    allowed_names = {"input": value, "true": True, "false": False, "null": None, "len": len}
    return eval(expression, {"__builtins__": {}}, allowed_names)


def _coerce_scalar(value: str, input_value: Any) -> Any:
    text = str(value)
    if text == "input":
        return input_value
    if text.lower() == "true":
        return True
    if text.lower() == "false":
        return False
    if text.lower() == "null":
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _map_items(value: Any, fn: Any) -> Any:
    if isinstance(value, list):
        return [fn(item) for item in value]
    return fn(value)


def _workflow_by_id(workflow_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    workspace = _workspace_payload()
    workflow = next((item for item in workspace.get("projects", []) if item.get("id") == workflow_id), None)
    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return workspace, workflow


def _render_template(template: str, value: Any) -> str:
    text = str(template)
    return text.replace("{{input}}", json.dumps(value, ensure_ascii=False))


def _run_http(params: dict[str, Any], value: Any) -> dict[str, Any]:
    method = str(params.get("method", "GET")).upper()
    url = resolve_secret_value(DATA_DIR, _render_template(str(params.get("url", "")), value))
    body = _render_template(str(params.get("body", "")), value).encode("utf-8") if method != "GET" else None
    request = urllib.request.Request(url, data=body, method=method)
    request.add_header("Content-Type", "application/json")

    auth_type = str(params.get("auth_type", "none")).strip().lower()
    auth_secret = resolve_secret_value(DATA_DIR, params.get("auth_token"), params.get("credential"))
    if auth_type == "bearer" and auth_secret:
        request.add_header("Authorization", f"Bearer {auth_secret}")
    elif auth_type == "basic" and auth_secret:
        encoded = base64.b64encode(auth_secret.encode("utf-8")).decode("ascii")
        request.add_header("Authorization", f"Basic {encoded}")

    raw_headers = params.get("headers")
    if isinstance(raw_headers, str) and raw_headers.strip():
        try:
            parsed_headers = json.loads(raw_headers)
            if isinstance(parsed_headers, dict):
                for h_key, h_val in parsed_headers.items():
                    request.add_header(str(h_key), resolve_secret_value(DATA_DIR, str(h_val)))
        except json.JSONDecodeError:
            pass
    elif isinstance(raw_headers, dict):
        for h_key, h_val in raw_headers.items():
            request.add_header(str(h_key), resolve_secret_value(DATA_DIR, str(h_val)))

    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read().decode("utf-8", errors="replace")
        try:
            payload: Any = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        return {"status": response.status, "url": url, "body": payload}


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
    request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        if value:
            request.add_header(key, value)
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"text": raw}


def _chat_with_provider(
    message: str,
    provider: str = "local",
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    provider = (provider or "local").lower()
    if provider == "ollama":
        resolved_model = model or "llama3.2"
        root = (base_url or "http://127.0.0.1:11434").rstrip("/")
        payload = {"model": resolved_model, "messages": [{"role": "user", "content": message}], "stream": False}
        data = _post_json(f"{root}/api/chat", payload)
        reply = data.get("message", {}).get("content") or data.get("response") or json.dumps(data)
        return {"reply": reply, "provider": "ollama", "model": resolved_model}
    if provider in {"openai", "openai-compatible", "compatible"}:
        resolved_model = model or "gpt-4o-mini"
        root = (base_url or "https://api.openai.com/v1").rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        payload = {"model": resolved_model, "messages": [{"role": "user", "content": message}]}
        data = _post_json(f"{root}/chat/completions", payload, headers)
        reply = data.get("choices", [{}])[0].get("message", {}).get("content") or json.dumps(data)
        return {"reply": reply, "provider": provider, "model": resolved_model}
    return {
        "reply": (
            "Local placeholder mode is active. Choose Ollama or OpenAI-compatible "
            f"settings to use a real model. You said: {message}"
        ),
        "provider": "local",
        "model": model or "placeholder",
    }


def _run_step(agent: str, params: dict[str, Any], value: Any) -> tuple[Any, str]:
    if agent in {"manual_trigger", "webhook", "schedule_trigger"}:
        return {"triggered": True, "input": value, "params": params}, "Trigger fired"
    if agent == "transform":
        return _safe_eval(str(params.get("expression", "input")), value), "Data transformed"
    if agent == "condition":
        passed = bool(_safe_eval(str(params.get("condition", "true")), value))
        return {"passed": passed, "input": value}, "Condition passed" if passed else "Condition stopped"
    if agent == "switch":
        selected = _safe_eval(str(params.get("value", "input")), value)
        cases = [case.strip() for case in str(params.get("cases", "default")).split(",") if case.strip()]
        branch = str(selected) if str(selected) in cases else "default"
        return {"branch": branch, "value": selected, "input": value}, f"Switch selected {branch}"
    if agent == "merge":
        mode = str(params.get("mode", "combine")).strip().lower()
        items = value if isinstance(value, list) else [value]
        if mode == "append":
            flat: list[Any] = []
            for item in items:
                if isinstance(item, list):
                    flat.extend(item)
                else:
                    flat.append(item)
            return flat, f"Merged {len(flat)} item(s) (append)"
        merged: dict[str, Any] = {}
        extras: list[Any] = []
        for item in items:
            if isinstance(item, dict):
                merged.update(item)
            else:
                extras.append(item)
        if extras:
            merged["items"] = extras
        return (merged if merged else value), f"Merged {len(items)} branch(es) (combine)"
    if agent == "wait":
        try:
            seconds = float(params.get("seconds", "1"))
        except (TypeError, ValueError):
            seconds = 1.0
        seconds = max(0.0, min(seconds, 60.0))
        if seconds > 0:
            time.sleep(seconds)
        return value, f"Waited {seconds:g}s"
    if agent == "noop":
        return value, "Data passed through"
    if agent == "stop_error":
        raise RuntimeError(str(params.get("message", "Workflow stopped")))
    if agent == "http_request":
        return _run_http(params, value), "HTTP request completed"
    if agent == "set_data":
        field = str(params.get("field", "value"))
        new_value = _coerce_scalar(str(params.get("value", "")), value)

        def set_field(item: Any) -> Any:
            if isinstance(item, dict):
                return {**item, field: new_value}
            return {field: new_value, "input": item}

        return _map_items(value, set_field), f"Set field {field}"
    if agent == "filter_items":
        items = value if isinstance(value, list) else [value]
        condition = str(params.get("condition", "true"))
        return [item for item in items if bool(_safe_eval(condition, item))], "Items filtered"
    if agent == "sort_items":
        items = value if isinstance(value, list) else [value]
        field = str(params.get("field", "id"))
        reverse = str(params.get("reverse", "false")).lower() == "true"
        return sorted(items, key=lambda item: item.get(field) if isinstance(item, dict) else item, reverse=reverse), "Items sorted"
    if agent == "limit_items":
        items = value if isinstance(value, list) else [value]
        return items[: int(params.get("count", "10"))], "Items limited"
    if agent == "code":
        return _safe_eval(str(params.get("expression", "input")), value), "Code expression evaluated"
    if agent == "file_write":
        requested = Path(str(params.get("path", ".chandu-studio/output.json")))
        target = requested if requested.is_absolute() else ROOT / requested
        target.resolve().relative_to(ROOT.resolve())
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        return {"path": str(target), "written": True, "input": value}, "File written"
    if agent == "file_read":
        requested = Path(str(params.get("path", ".chandu-studio/output.json")))
        target = requested if requested.is_absolute() else ROOT / requested
        target.resolve().relative_to(ROOT.resolve())
        if not target.exists():
            raise FileNotFoundError(f"File not found: {target}")
        raw = target.read_text(encoding="utf-8")
        try:
            content: Any = json.loads(raw)
        except json.JSONDecodeError:
            content = raw
        return {"path": str(target), "content": content}, "File read"
    if agent == "rename_keys":
        raw_map = str(params.get("mapping", ""))
        pairs: list[tuple[str, str]] = []
        for entry in raw_map.split(","):
            if ":" in entry:
                old_k, new_k = entry.split(":", 1)
                if old_k.strip() and new_k.strip():
                    pairs.append((old_k.strip(), new_k.strip()))

        def _rename(item: Any) -> Any:
            if not isinstance(item, dict):
                return item
            updated = dict(item)
            for old_k, new_k in pairs:
                if old_k in updated:
                    updated[new_k] = updated.pop(old_k)
            return updated

        return _map_items(value, _rename), f"Renamed {len(pairs)} key(s)"
    if agent == "aggregate":
        items = value if isinstance(value, list) else [value]
        op = str(params.get("operation", "count")).strip().lower()
        field = str(params.get("field", "")).strip()
        if op == "count":
            return {"operation": "count", "result": len(items), "count": len(items)}, f"Counted {len(items)} item(s)"
        nums: list[float] = []
        for item in items:
            raw_v = item.get(field) if isinstance(item, dict) and field else item
            if isinstance(raw_v, (int, float)) and not isinstance(raw_v, bool):
                nums.append(float(raw_v))
        if not nums:
            return {"operation": op, "field": field, "result": 0, "count": 0}, f"Aggregate {op} (no numeric values)"
        if op == "sum":
            agg = sum(nums)
        elif op == "avg":
            agg = sum(nums) / len(nums)
        elif op == "min":
            agg = min(nums)
        elif op == "max":
            agg = max(nums)
        else:
            raise ValueError(f"Unsupported aggregate operation: {op}")
        return {"operation": op, "field": field, "result": agg, "count": len(nums)}, f"Aggregated {op} = {agg}"
    if agent == "github":
        return run_github(params, value, DATA_DIR)
    if agent == "slack":
        return run_slack(params, value, DATA_DIR)
    if agent == "discord":
        return run_discord(params, value, DATA_DIR)
    if agent == "telegram":
        return run_telegram(params, value, DATA_DIR)
    if agent == "smtp_email":
        return run_smtp_email(params, value, DATA_DIR)
    if agent == "notion":
        return run_notion(params, value, DATA_DIR)
    if agent == "airtable":
        return run_airtable(params, value, DATA_DIR)
    if agent == "database_query":
        return run_database_query(params, value, ROOT)
    if agent == "memory":
        return run_memory(params, value, DATA_DIR)
    if agent == "document_loader":
        return run_document_loader(params, value, ROOT)
    if agent == "text_splitter":
        return run_text_splitter(params, value)
    if agent == "vector_store":
        return run_vector_store(params, value, DATA_DIR)
    if agent == "retrieval":
        return run_retrieval(params, value, DATA_DIR)
    if agent == "ai_agent":
        return run_ai_agent(params, value, ROOT, DATA_DIR, _chat_with_provider)
    if agent == "llm_chat":
        prompt = _render_template(str(params.get("prompt", "{{input}}")), value)
        resolved_key = resolve_secret_value(DATA_DIR, params.get("api_key"), params.get("credential"))
        result = _chat_with_provider(
            prompt,
            provider=str(params.get("provider", "local")),
            model=str(params.get("model", "")) or None,
            base_url=str(params.get("base_url", "")) or None,
            api_key=resolved_key or None,
        )
        return result, "AI step completed"
    return {"input": value, "params": params}, "Step completed"


def _select_next_edges(
    agent: str,
    params: dict[str, Any],
    output: Any,
    outgoing: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str | None]:
    if not outgoing:
        return [], None

    if agent == "condition":
        passed = bool(output.get("passed", False)) if isinstance(output, dict) else bool(output)
        target_branch = "true" if passed else "false"
        labeled = [
            edge for edge in outgoing
            if str(edge.get("branch") or edge.get("label") or "").strip().lower() in {"true", "false"}
        ]
        if labeled:
            matched = [
                edge for edge in labeled
                if str(edge.get("branch") or edge.get("label") or "").strip().lower() == target_branch
            ]
            return matched, f"IF routed to {target_branch} branch"
        if len(outgoing) >= 2:
            chosen = [outgoing[0]] if passed else [outgoing[1]]
            return chosen, f"IF routed to {target_branch} branch (edge {1 if passed else 2})"
        if passed:
            return outgoing, "IF condition true — continuing"
        return [], "IF condition false — branch skipped"

    if agent == "switch":
        branch = str(output.get("branch", "default")) if isinstance(output, dict) else "default"
        branch_lower = branch.lower()
        labeled = [
            edge for edge in outgoing
            if str(edge.get("branch") or edge.get("label") or "").strip()
        ]
        if labeled:
            matched = [
                edge for edge in labeled
                if str(edge.get("branch") or edge.get("label") or "").strip().lower() == branch_lower
            ]
            if not matched:
                matched = [
                    edge for edge in labeled
                    if str(edge.get("branch") or edge.get("label") or "").strip().lower() == "default"
                ]
            return matched, f"Switch routed to '{branch}'"
        cases = [case.strip() for case in str(params.get("cases", "default")).split(",") if case.strip()]
        if "default" not in [c.lower() for c in cases]:
            cases.append("default")
        case_index = next((idx for idx, case in enumerate(cases) if case.lower() == branch_lower), -1)
        if 0 <= case_index < len(outgoing):
            return [outgoing[case_index]], f"Switch routed to '{branch}' (edge {case_index + 1})"
        return [], f"Switch branch '{branch}' had no connected edge"

    return outgoing, None


def _execute_workflow(
    workflow: Any,
    initial_input: Any = None,
    trigger_node_id: str | None = None,
) -> dict[str, Any]:
    logs: list[str] = []
    output: dict[str, Any] = {"summary": "Workflow completed locally", "steps": []}
    current: Any = initial_input if initial_input is not None else {"started_at": int(time.time())}
    status = "success"

    if isinstance(workflow, dict) and isinstance(workflow.get("nodes"), list):
        nodes = [node for node in workflow.get("nodes", []) if isinstance(node, dict)]
        edges = [edge for edge in workflow.get("edges", []) if isinstance(edge, dict)]
        nodes_by_id = {str(node.get("id")): node for node in nodes if node.get("id")}
        outgoing_map: dict[str, list[dict[str, Any]]] = {}
        incoming_ids: set[str] = set()
        for edge in edges:
            src = str(edge.get("source", ""))
            tgt = str(edge.get("target", ""))
            if src and tgt:
                outgoing_map.setdefault(src, []).append(edge)
                incoming_ids.add(tgt)

        if trigger_node_id and trigger_node_id in nodes_by_id:
            starters = [nodes_by_id[trigger_node_id]]
        else:
            starters = [node for node in nodes if str(node.get("id")) not in incoming_ids] or nodes[:1]

        queue: list[tuple[dict[str, Any], Any]] = [(node, current) for node in starters]
        merge_buffers: dict[str, list[Any]] = {}
        queued_merges: set[str] = set()
        visited: set[str] = set()
        step_index = 0

        while queue or queued_merges:
            if not queue and queued_merges:
                merge_id = next(iter(queued_merges))
                queued_merges.remove(merge_id)
                merge_node = nodes_by_id.get(merge_id)
                if merge_node and merge_id not in visited:
                    queue.append((merge_node, merge_buffers.get(merge_id, [])))
                continue

            node, step_input = queue.pop(0)
            node_id = str(node.get("id") or f"node_{step_index + 1}")
            if node_id in visited:
                continue
            visited.add(node_id)
            step_index += 1

            agent = node.get("type") or node.get("id") or "unknown"
            label = node.get("label") or node.get("data", {}).get("label") or node_id
            params = node.get("params") or node.get("data", {}).get("params", {}) or {}
            logs.append(f"Running {label} ({agent})")

            try:
                step_output, message = _run_step(agent, params, step_input)
            except Exception as exc:  # noqa: BLE001 - return readable workflow failure details.
                status = "failed"
                message = f"{label} ({agent}) failed: {exc}"
                logs.append(message)
                output["steps"].append(
                    {
                        "index": step_index,
                        "node_id": node_id,
                        "agent": agent,
                        "label": label,
                        "params": redact_params(params),
                        "status": "failed",
                        "input": step_input,
                        "error": str(exc),
                    }
                )
                break

            current = step_output
            output["steps"].append(
                {
                    "index": step_index,
                    "node_id": node_id,
                    "agent": agent,
                    "label": label,
                    "params": redact_params(params),
                    "status": "success",
                    "message": message,
                    "input": step_input,
                    "output": step_output,
                }
            )
            logs.append(f"{label} finished: {message}")

            next_edges, route_note = _select_next_edges(agent, params, step_output, outgoing_map.get(node_id, []))
            if route_note:
                logs.append(route_note)
            for edge in next_edges:
                target_id = str(edge.get("target", ""))
                target_node = nodes_by_id.get(target_id)
                if not target_node or target_id in visited:
                    continue
                if target_node.get("type") == "merge":
                    merge_buffers.setdefault(target_id, []).append(step_output)
                    queued_merges.add(target_id)
                else:
                    queue.append((target_node, step_output))
    else:
        steps = _normalize_steps(workflow)
        for index, step in enumerate(steps, start=1):
            agent = step["agent"]
            logs.append(f"Running {agent}")
            try:
                current, message = _run_step(agent, step.get("params", {}), current)
            except Exception as exc:  # noqa: BLE001 - return readable workflow failure details.
                status = "failed"
                message = f"{agent} failed: {exc}"
                logs.append(message)
                output["steps"].append(
                    {
                        "index": index,
                        "agent": agent,
                        "label": step.get("label", agent),
                        "params": step.get("params", {}),
                        "status": "failed",
                        "error": str(exc),
                    }
                )
                break
            result = {
                "index": index,
                "agent": agent,
                "label": step.get("label", agent),
                "params": step.get("params", {}),
                "status": "success",
                "message": message,
                "output": current,
            }
            output["steps"].append(result)
            logs.append(f"{agent} finished")

            if agent == "condition" and isinstance(current, dict) and not current.get("passed", True):
                logs.append("Workflow stopped by condition")
                break

    output["final"] = current
    execution = {
        "id": str(uuid.uuid4()),
        "workflow_id": workflow.get("id") if isinstance(workflow, dict) else None,
        "workflow_name": workflow.get("name") if isinstance(workflow, dict) else None,
        "created_at": int(time.time()),
        "status": status,
        "logs": logs,
        "output": output,
    }
    history = _read_json(EXECUTIONS_FILE, [])
    history.insert(0, execution)
    _write_json(EXECUTIONS_FILE, history[:50])
    return {"logs": logs, "output": output, "execution": execution}


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "service": "chandu-studio-local-api"}


@app.get("/agents")
def agents() -> dict[str, Any]:
    # Keep the old frontend contract while exposing richer catalog metadata.
    return {
        "agents": [node["id"] for node in NODE_CATALOG],
        "nodes": NODE_CATALOG,
    }


@app.get("/node-catalog")
def node_catalog() -> dict[str, Any]:
    return {"nodes": NODE_CATALOG}


@app.post("/run-workflow")
def run_workflow(request: WorkflowRequest) -> dict[str, Any]:
    return _execute_workflow(request.workflow)


@app.get("/projects")
def get_projects() -> dict[str, Any]:
    return _workspace_payload()


@app.post("/projects")
def save_projects(request: ProjectsRequest) -> dict[str, Any]:
    payload = {"projects": request.projects, "activeProjectId": request.activeProjectId}
    _save_workspace(payload)
    return {"ok": True, **payload}


@app.post("/projects/import")
def import_project(request: ImportProjectRequest) -> dict[str, Any]:
    workspace = _workspace_payload()
    projects = workspace.get("projects") or []
    project = request.project
    if not project.get("id"):
        project["id"] = f"project_{uuid.uuid4().hex[:8]}"
    projects = [item for item in projects if item.get("id") != project["id"]]
    projects.append(project)
    payload = {"projects": projects, "activeProjectId": project["id"]}
    _write_json(PROJECTS_FILE, payload)
    return {"ok": True, **payload}


@app.get("/workflows")
def list_workflows(q: str | None = None, tag: str | None = None, active: bool | None = None) -> dict[str, Any]:
    workspace = _workspace_payload()
    workflows = workspace.get("projects", [])
    if q:
        query = q.lower()
        workflows = [item for item in workflows if query in str(item.get("name", "")).lower()]
    if tag:
        workflows = [item for item in workflows if tag in item.get("tags", [])]
    if active is not None:
        workflows = [item for item in workflows if bool(item.get("active", False)) is active]
    return {"workflows": workflows, "activeWorkflowId": workspace.get("activeProjectId")}


@app.post("/workflows")
def create_workflow(request: WorkflowUpsertRequest) -> dict[str, Any]:
    workspace = _workspace_payload()
    workflow = request.workflow
    workflow["id"] = workflow.get("id") or f"workflow_{uuid.uuid4().hex[:8]}"
    workflow["name"] = workflow.get("name") or "Untitled Workflow"
    workflow["nodes"] = workflow.get("nodes") or []
    workflow["edges"] = workflow.get("edges") or []
    workflow["tags"] = workflow.get("tags") or []
    workflow["active"] = bool(workflow.get("active", False))
    projects = [item for item in workspace.get("projects", []) if item.get("id") != workflow["id"]]
    projects.append(workflow)
    payload = {"projects": projects, "activeProjectId": workflow["id"]}
    _save_workspace(payload)
    return {"ok": True, "workflow": workflow}


@app.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: str) -> dict[str, Any]:
    _, workflow = _workflow_by_id(workflow_id)
    return {"workflow": workflow}


@app.put("/workflows/{workflow_id}")
def update_workflow(workflow_id: str, request: WorkflowUpsertRequest) -> dict[str, Any]:
    workspace, existing = _workflow_by_id(workflow_id)
    workflow = {**existing, **request.workflow, "id": workflow_id}
    projects = [workflow if item.get("id") == workflow_id else item for item in workspace.get("projects", [])]
    payload = {"projects": projects, "activeProjectId": workspace.get("activeProjectId") or workflow_id}
    _save_workspace(payload)
    return {"ok": True, "workflow": workflow}


@app.delete("/workflows/{workflow_id}")
def delete_workflow(workflow_id: str) -> dict[str, Any]:
    workspace, _ = _workflow_by_id(workflow_id)
    projects = [item for item in workspace.get("projects", []) if item.get("id") != workflow_id]
    payload = {
        "projects": projects,
        "activeProjectId": projects[0].get("id") if projects else None,
    }
    _save_workspace(payload)
    return {"ok": True, **payload}


@app.post("/workflows/{workflow_id}/run")
def run_saved_workflow(workflow_id: str) -> dict[str, Any]:
    _, workflow = _workflow_by_id(workflow_id)
    return _execute_workflow(workflow)


@app.post("/workflows/{workflow_id}/activate")
def activate_workflow(workflow_id: str) -> dict[str, Any]:
    workspace, workflow = _workflow_by_id(workflow_id)
    workflow["active"] = True
    projects = [workflow if item.get("id") == workflow_id else item for item in workspace.get("projects", [])]
    payload = {"projects": projects, "activeProjectId": workflow_id}
    _save_workspace(payload)
    return {"ok": True, "workflow": workflow}


@app.post("/workflows/{workflow_id}/deactivate")
def deactivate_workflow(workflow_id: str) -> dict[str, Any]:
    workspace, workflow = _workflow_by_id(workflow_id)
    workflow["active"] = False
    projects = [workflow if item.get("id") == workflow_id else item for item in workspace.get("projects", [])]
    payload = {"projects": projects, "activeProjectId": workspace.get("activeProjectId")}
    _save_workspace(payload)
    return {"ok": True, "workflow": workflow}


@app.get("/download/workspace")
def download_workspace() -> JSONResponse:
    return _download_response("chandu-studio-workspace.json", _workspace_payload())


@app.get("/download/project/{project_id}")
def download_project(project_id: str) -> JSONResponse:
    workspace = _workspace_payload()
    project = next((item for item in workspace.get("projects", []) if item.get("id") == project_id), None)
    if project is None:
        project = {"error": "Project not found", "projectId": project_id}
    name = str(project.get("name", "project")).lower().replace(" ", "-")
    return _download_response(f"{name}-workflow.json", project)


@app.post("/save-workflow")
def save_workflow(request: WorkflowRequest) -> dict[str, Any]:
    _write_json(WORKFLOW_FILE, request.workflow)
    return {"ok": True, "path": str(WORKFLOW_FILE)}


@app.get("/load-workflow")
def load_workflow() -> dict[str, Any]:
    return {"workflow": _read_json(WORKFLOW_FILE, None)}


@app.get("/executions")
def executions() -> dict[str, Any]:
    return {"executions": _read_json(EXECUTIONS_FILE, [])}


@app.get("/credentials")
def get_credentials() -> dict[str, Any]:
    return {"credentials": list_credentials(DATA_DIR)}


@app.post("/credentials")
def create_credential(request: CredentialCreateRequest) -> dict[str, Any]:
    try:
        saved = save_credential(DATA_DIR, request.name, request.provider, request.secret)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "credential": saved}


@app.delete("/credentials/{cred_id}")
def remove_credential(cred_id: str) -> dict[str, Any]:
    if not delete_credential(DATA_DIR, cred_id):
        raise HTTPException(status_code=404, detail="Credential not found")
    return {"ok": True, "deleted": cred_id}


@app.post("/chat")
def chat(request: ChatRequest) -> dict[str, Any]:
    result = _chat_with_provider(
        request.message,
        provider=request.provider or request.llm,
        model=request.model,
        base_url=request.base_url,
        api_key=request.api_key,
    )
    return {"result": {"chat_response": result}}


def _normalize_webhook_path(raw_path: str) -> str:
    cleaned = "/" + str(raw_path or "").strip().strip("/")
    if cleaned.startswith("/webhook/"):
        cleaned = cleaned[len("/webhook"):]
    return cleaned or "/"


@app.api_route("/webhook/{webhook_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def trigger_webhook(webhook_path: str, request: Request) -> dict[str, Any]:
    target = _normalize_webhook_path(webhook_path)
    workspace = _workspace_payload()
    projects = workspace.get("projects", [])

    matched_workflow: dict[str, Any] | None = None
    matched_node_id: str | None = None
    available_paths: list[str] = []

    # Prefer active workflows first, then fall back to any saved workflow with a matching webhook node.
    ordered_projects = sorted(projects, key=lambda p: not bool(p.get("active", False)))
    for workflow in ordered_projects:
        for node in workflow.get("nodes", []):
            if not isinstance(node, dict) or node.get("type") != "webhook":
                continue
            params = node.get("params") or node.get("data", {}).get("params", {}) or {}
            node_path = _normalize_webhook_path(str(params.get("path", "")))
            available_paths.append(f"/webhook{node_path}")
            if node_path == target and matched_workflow is None:
                matched_workflow = workflow
                matched_node_id = str(node.get("id"))

    if matched_workflow is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": f"No saved workflow listens on /webhook{target}",
                "available_webhooks": sorted(set(available_paths)),
            },
        )

    raw_body = await request.body()
    body_payload: Any = None
    if raw_body:
        text_body = raw_body.decode("utf-8", errors="replace")
        try:
            body_payload = json.loads(text_body)
        except json.JSONDecodeError:
            body_payload = text_body

    initial_input = {
        "method": request.method,
        "path": f"/webhook{target}",
        "query": dict(request.query_params),
        "body": body_payload,
        "received_at": int(time.time()),
    }
    result = _execute_workflow(
        matched_workflow,
        initial_input=initial_input,
        trigger_node_id=matched_node_id,
    )
    return {
        "ok": result["execution"]["status"] == "success",
        "workflow_id": matched_workflow.get("id"),
        "workflow_name": matched_workflow.get("name"),
        **result,
    }


# ---------------------------------------------------------------------------
# Phase 4: Platform — Queue Mode, Scheduler, Webhooks Registry, Auth & UI
# ---------------------------------------------------------------------------

JOB_QUEUE = LocalJobQueue(lambda: DATA_DIR, max_workers=4)
SCHEDULER = WorkflowScheduler(
    get_projects_fn=lambda: _workspace_payload().get("projects", []),
    run_workflow_fn=lambda wf, initial, nid: _execute_workflow(wf, initial_input=initial, trigger_node_id=nid),
)


@app.on_event("startup")
def _start_platform_services() -> None:
    sync_webhook_registry(DATA_DIR, _workspace_payload().get("projects", []), _normalize_webhook_path)
    SCHEDULER.start(poll_seconds=15.0)


@app.on_event("shutdown")
def _stop_platform_services() -> None:
    SCHEDULER.stop()


@app.middleware("http")
async def _optional_api_token_guard(request: Request, call_next: Any) -> Any:
    if not auth_required():
        return await call_next(request)
    public_prefixes = ("/", "/health", "/docs", "/openapi.json", "/auth/login", "/auth/register", "/webhook/")
    if request.url.path in {"/", "/health", "/docs", "/openapi.json", "/auth/login", "/auth/register"} or request.url.path.startswith("/webhook/"):
        return await call_next(request)
    auth_header = request.headers.get("Authorization", "")
    token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else request.headers.get("X-API-Key", "")
    if not verify_api_token(DATA_DIR, token):
        return JSONResponse({"detail": "Unauthorized: valid Bearer token or X-API-Key required"}, status_code=401)
    return await call_next(request)


@app.get("/", include_in_schema=False)
def serve_ui() -> Any:
    ui_index = ROOT / "resources" / "app" / "build" / "index.html"
    if ui_index.exists():
        return FileResponse(ui_index)
    return {"service": "chandu-studio-local-api", "docs": "/docs"}


@app.get("/ck-labs-logo.jpg", include_in_schema=False)
def serve_ck_logo() -> Any:
    logo_path = ROOT / "resources" / "app" / "build" / "ck-labs-logo.jpg"
    if logo_path.exists():
        return FileResponse(logo_path, media_type="image/jpeg")
    raise HTTPException(status_code=404, detail="Logo not found")


@app.get("/ck-labs-intro.mp4", include_in_schema=False)
def serve_ck_intro() -> Any:
    video_path = ROOT / "resources" / "app" / "build" / "ck-labs-intro.mp4"
    if video_path.exists():
        return FileResponse(video_path, media_type="video/mp4")
    raise HTTPException(status_code=404, detail="Intro video not found")


@app.get("/webhooks")
def list_webhooks() -> dict[str, Any]:
    entries = sync_webhook_registry(DATA_DIR, _workspace_payload().get("projects", []), _normalize_webhook_path)
    return {"webhooks": entries}


@app.post("/workflows/{workflow_id}/enqueue")
def enqueue_workflow(workflow_id: str) -> dict[str, Any]:
    _, workflow = _workflow_by_id(workflow_id)
    job = JOB_QUEUE.enqueue(workflow, _execute_workflow)
    return {"ok": True, "job": job}


@app.get("/jobs")
def list_jobs() -> dict[str, Any]:
    return {"jobs": JOB_QUEUE.list_jobs()}


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    job = JOB_QUEUE.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"job": job}


@app.post("/auth/register")
def auth_register(request: AuthRegisterRequest) -> dict[str, Any]:
    try:
        user = register_user(DATA_DIR, request.email, request.password, request.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "user": user}


@app.post("/auth/login")
def auth_login(request: AuthLoginRequest) -> dict[str, Any]:
    user = authenticate_user(DATA_DIR, request.email, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_api_token(DATA_DIR, f"session-{user['email']}", role=user["role"], user_id=user["id"])
    return {"ok": True, "user": user, "token": token["token"], "token_id": token["id"]}


@app.get("/auth/users")
def auth_users() -> dict[str, Any]:
    return {"users": list_users(DATA_DIR)}


@app.get("/auth/tokens")
def auth_list_tokens() -> dict[str, Any]:
    return {"tokens": list_api_tokens(DATA_DIR)}


@app.post("/auth/tokens")
def auth_create_token(request: TokenCreateRequest) -> dict[str, Any]:
    token = create_api_token(DATA_DIR, request.name, role=request.role)
    return {"ok": True, "token": token}


@app.delete("/auth/tokens/{token_id}")
def auth_delete_token(token_id: str) -> dict[str, Any]:
    if not delete_api_token(DATA_DIR, token_id):
        raise HTTPException(status_code=404, detail="Token not found")
    return {"ok": True, "deleted": token_id}
