$ErrorActionPreference = "Stop"

if (!(Test-Path "venv\Scripts\python.exe")) {
  python -m venv --system-site-packages venv
}

venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8001 --reload
