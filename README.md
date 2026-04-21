# Chandu Studio

Chandu Studio is a local-first automation workflow builder inspired by n8n. The goal is to make a desktop app where you can create projects, connect automation nodes, run workflows locally, inspect results, and later add real integrations.

## What Works Now

- Desktop Electron shell
- Local FastAPI backend
- Multiple workflow projects
- Searchable node palette
- Draggable workflow nodes
- Node connections with shift-click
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
  - HTTP Request
  - Write File
  - AI Chat placeholder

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
- Add import workflow from JSON
- Add reusable custom nodes
- Add tests for each node runner
- Package from source instead of editing an installed app folder
