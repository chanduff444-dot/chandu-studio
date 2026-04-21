const { app, BrowserWindow } = require("electron");
const path = require("path");
const { spawn } = require("child_process");

let backendProcess = null;
let mainWindow = null;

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
      "127.0.0.1",
      "--port",
      "8000"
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
    mainWindow.loadURL("http://localhost:3000");
  } else {
    // Production build
    mainWindow.loadFile(
      path.join(__dirname, "build", "index.html")
    );
  }
}

app.whenReady().then(() => {
  startBackend();

  // Give the local API enough time to bind before the UI loads.
  setTimeout(createWindow, 3000);
});

app.on("window-all-closed", () => {
  if (backendProcess) backendProcess.kill();
  if (process.platform !== "darwin") app.quit();
});
