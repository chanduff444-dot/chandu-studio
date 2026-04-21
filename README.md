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
