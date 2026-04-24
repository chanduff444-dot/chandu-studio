const { app, BrowserWindow } = require("electron");
const path = require("path");
const { spawn } = require("child_process");

let backendProcess = null;
let mainWindow = null;

const BACKEND_HOST = "127.0.0.1";
const BACKEND_PORT = 8001;
const API_BASE = `http://${BACKEND_HOST}:${BACKEND_PORT}`;

function startBackend() {
  const appRoot = app.isPackaged
    ? path.join(process.resourcesPath, "..")
    : path.join(__dirname, "..");
  const pythonPath = path.join(appRoot, "venv", "Scripts", "python.exe");

  backendProcess = spawn(
    pythonPath,
    [
      "-m",
      "uvicorn",
      "api.app:app",
      "--host",
      BACKEND_HOST,
      "--port",
      String(BACKEND_PORT)
    ],
    {
      cwd: appRoot,
      shell: true,
      windowsHide: true
    }
  );

  backendProcess.stdout.on("data", (d) =>
    console.log("[Backend]", d.toString())
  );
  backendProcess.stderr.on("data", (d) =>
    console.error("[Backend ERROR]", d.toString())
  );
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    webPreferences: {
      contextIsolation: true
    }
  });

  const isDev = !app.isPackaged;

  if (isDev) {
    // React dev server
    mainWindow.loadURL(`http://localhost:3000?api=${encodeURIComponent(API_BASE)}`);
  } else {
    // Production build
    mainWindow.loadFile(path.join(__dirname, "build", "index.html"), {
      search: `api=${encodeURIComponent(API_BASE)}`
    });
  }
}

app.whenReady().then(() => {
  startBackend();

  // Give the local API enough time to bind before the UI loads.
  setTimeout(createWindow, 2000);
});

app.on("window-all-closed", () => {
  if (backendProcess) backendProcess.kill();
  if (process.platform !== "darwin") app.quit();
});
