from __future__ import annotations

import json
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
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


class ProjectsRequest(BaseModel):
    projects: list[dict[str, Any]] = Field(default_factory=list)
    activeProjectId: str | None = None


class ImportProjectRequest(BaseModel):
    project: dict[str, Any]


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
        "description": "Send text to a local model or future LLM provider.",
        "params": {"model": "ollama", "prompt": "{{input}}"},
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


def _run_step(agent: str, params: dict[str, Any], value: Any) -> tuple[Any, str]:
    if agent in {"manual_trigger", "webhook"}:
        return {"triggered": True, "input": value, "params": params}, "Trigger fired"
    if agent == "transform":
        return _safe_eval(str(params.get("expression", "input")), value), "Data transformed"
    if agent == "condition":
        passed = bool(_safe_eval(str(params.get("condition", "true")), value))
        return {"passed": passed, "input": value}, "Condition passed" if passed else "Condition stopped"
    if agent == "http_request":
        return _run_http(params, value), "HTTP request completed"
    if agent == "file_write":
        requested = Path(str(params.get("path", ".chandu-studio/output.json")))
        target = requested if requested.is_absolute() else ROOT / requested
        target.resolve().relative_to(ROOT.resolve())
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        return {"path": str(target), "written": True, "input": value}, "File written"
    if agent == "llm_chat":
        prompt = _render_template(str(params.get("prompt", "{{input}}")), value)
        return {"reply": f"Local response placeholder for: {prompt[:240]}", "model": params.get("model", "local")}, "AI step completed"
    return {"input": value, "params": params}, "Step completed"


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
    steps = _normalize_steps(request.workflow)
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
        "created_at": int(time.time()),
        "status": status,
        "logs": logs,
        "output": output,
    }
    history = _read_json(EXECUTIONS_FILE, [])
    history.insert(0, execution)
    _write_json(EXECUTIONS_FILE, history[:50])

    return {"logs": logs, "output": output, "execution": execution}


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
    reply = (
        "I am running locally. The next missing n8n-style pieces are "
        "real node integrations, credential storage, triggers, and execution history. "
        f"You said: {request.message}"
    )
    return {"result": {"chat_response": {"reply": reply}}}
