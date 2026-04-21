# Chandu Studio

Chandu Studio is a local-first automation workflow builder inspired by n8n. The goal is to make a desktop app where you can create projects, connect automation nodes, run workflows locally, inspect results, and later add real integrations.

## What Works Now

- Desktop Electron shell
- Local FastAPI backend
- Multiple workflow projects
- Searchable node palette
- Draggable workflow nodes
- Node connections with shift-click
- Zoom/pan with fit-to-view and focus selected
- Minimap with viewport overlay
- Marquee and multi-select
- Copy/paste and delete selected nodes
- Keyboard shortcuts for canvas controls
- Inspector for labels and parameters
- Workflow save/load
- Workflow JSON export
- Full workspace JSON export
- Workflow/project JSON import
- Duplicate/delete project actions
- Sample workflow generator
- Execution logs and run history
- Working local node execution for:
  - Manual Trigger
  - Webhook placeholder
  - Transform Data
  - IF Condition
  - Switch
  - No-Op
  - Stop And Error
  - Set Data
  - Filter Items
  - Sort Items
  - Limit Items
  - Code expression
  - HTTP Request
  - Write File
  - AI Chat placeholder
- REST API for workflow CRUD and execution

## Project Layout

```text
api/
  app.py                  Local FastAPI backend and workflow runner
resources/app/
  main.js                 Electron launcher
  build/index.html        Desktop UI entry
  build/static/js/        Frontend app script
  build/static/css/       Frontend styles
tools/
  extract-asar.js         Utility used to unpack the original Electron app
```

## Run The Backend In Development

```powershell
python -m venv --system-site-packages venv
venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000 --reload
```

Then open:

```text
resources/app/build/index.html
```

The installed desktop app starts the same backend automatically through `resources/app/main.js`.

## Creating And Downloading Workflows

1. Start Chandu Studio.
2. Click `+` to create a blank project, or `Sample` to create a working example.
3. Add nodes from the left palette.
4. Select a node and edit parameters in the right inspector.
5. Shift-click another node to connect the selected node to it.
6. Click `Run` to execute the workflow locally.
7. Click `Save` to persist the active workflow under `.chandu-studio/workflow.json`.
8. Click `Export` to download the active project as a workflow JSON file.
9. Click `Export All` to download the full workspace with every project.
10. Click `Import` to load a previously exported workflow or workspace JSON.

The `Write File` node can also create a real local output file. By default the sample workflow writes to:

```text
.chandu-studio/sample-output.json
```

## Workflow Expressions

The Transform and IF nodes support small local expressions using `input`.

Examples:

```python
input
input["body"]
len(input["steps"]) > 0
true
false
```

## Canvas Controls

### Mouse and Trackpad

- Wheel to zoom in and out
- Drag with middle mouse to pan
- Hold Space and drag to pan
- Drag on empty canvas to marquee select

### Keyboard

- `Ctrl` + `Shift` + `H` fit to view
- `Ctrl` + `Shift` + `F` focus selected
- `Ctrl` + `0` reset zoom
- `Ctrl` + `+` / `-` zoom in/out
- `Ctrl` + `A` select all
- `Ctrl` + `C` copy selection
- `Ctrl` + `V` paste selection
- `Delete` / `Backspace` delete selection
- `Esc` clear selection

## API Access

FastAPI automatically exposes interactive API docs:

```text
http://127.0.0.1:8000/docs
```

Useful endpoints:

```text
GET    /workflows
POST   /workflows
GET    /workflows/{workflow_id}
PUT    /workflows/{workflow_id}
DELETE /workflows/{workflow_id}
POST   /workflows/{workflow_id}/run
POST   /workflows/{workflow_id}/activate
POST   /workflows/{workflow_id}/deactivate
GET    /executions
GET    /download/workspace
GET    /download/project/{project_id}
```

## AI Chat Providers

The AI Chat panel can run in three modes:

- `Local Placeholder`: no setup, useful for testing the UI pipeline.
- `Ollama`: use a local Ollama server, usually `http://127.0.0.1:11434`, with a model such as `llama3.2`.
- `OpenAI Compatible`: use `https://api.openai.com/v1` or another compatible endpoint with an API key and model name.

The `AI Chat` workflow node supports the same provider-style fields:

```text
provider
model
base_url
api_key
prompt
```

API keys are currently stored in browser local storage or node params. Treat this as development mode until encrypted credential storage is added.

## Feature Matrix

| Area | Status |
| --- | --- |
| Visual canvas | Draggable nodes, edges, marquee select |
| Zoom/pan/minimap | Working with fit/focus and LOD |
| Node palette/search | Working |
| Undo/redo/copy/paste | Copy/paste working, undo/redo not yet |
| Core trigger/action/logic nodes | Started |
| JSON data pipeline | Started |
| Workflow CRUD | Working locally and through API |
| Import/export/download | Working as JSON |
| Execution history | Basic working history |
| Webhook production trigger | Placeholder only |
| Schedule/cron trigger | Not yet |
| Credentials/secrets | Not yet |
| Integrations | HTTP Request only |
| AI nodes | Placeholder local chat response |
| Multi-user/auth | Not yet |
| API docs | Working through FastAPI `/docs` |

## GitHub Notes

This folder began as an installed Electron app, so large runtime binaries are ignored in `.gitignore`. The repo should focus on source files:

- `api/`
- `resources/app/`
- `tools/`
- `README.md`
- `requirements.txt`
- `start-backend.ps1`

## Roadmap

- Replace placeholder AI node with real Ollama/OpenAI provider settings
- Add credential storage
- Add webhook listener persistence
- Add node categories and icons
- Add reusable custom nodes
- Add tests for each node runner
- Package from source instead of editing an installed app folder
