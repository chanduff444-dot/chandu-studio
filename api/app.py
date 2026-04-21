from __future__ import annotations

import json
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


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
        "description": "Placeholder for an incoming HTTP webhook trigger.",
        "params": {"path": "/webhook/local"},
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
    url = _render_template(str(params.get("url", "")), value)
    body = _render_template(str(params.get("body", "")), value).encode("utf-8") if method != "GET" else None
    request = urllib.request.Request(url, data=body, method=method)
    request.add_header("Content-Type", "application/json")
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
    if agent in {"manual_trigger", "webhook"}:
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
    if agent == "llm_chat":
        prompt = _render_template(str(params.get("prompt", "{{input}}")), value)
        result = _chat_with_provider(
            prompt,
            provider=str(params.get("provider", "local")),
            model=str(params.get("model", "")) or None,
            base_url=str(params.get("base_url", "")) or None,
            api_key=str(params.get("api_key", "")) or None,
        )
        return result, "AI step completed"
    return {"input": value, "params": params}, "Step completed"


def _execute_workflow(workflow: Any) -> dict[str, Any]:
    steps = _normalize_steps(workflow)
    logs: list[str] = []
    output: dict[str, Any] = {"summary": "Workflow completed locally", "steps": []}
    current: Any = {"started_at": int(time.time())}
    status = "success"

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
    _write_json(PROJECTS_FILE, payload)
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
