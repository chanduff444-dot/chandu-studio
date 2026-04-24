const API = (() => {
  const params = new URLSearchParams(window.location.search || "");
  const fromQuery = params.get("api");
  const fromStorage = localStorage.getItem("chandu-studio-api");
  const base = fromQuery || fromStorage || "http://127.0.0.1:8001";
  localStorage.setItem("chandu-studio-api", base);
  return base;
})();

const state = {
  projects: [],
  activeProjectId: null,
  catalog: [],
  selectedNodeId: null,
  selectedNodeIds: [],
  nodeStatus: {},
  logs: [],
  output: null,
  executions: [],
  chatReply: "",
  activeTopTab: "editor",
  aiSettings: {
    provider: "local",
    model: "llama3.2",
    baseUrl: "http://127.0.0.1:11434",
    apiKey: "",
  },
  dragging: null,
  panning: null,
  panMoved: false,
  suppressCanvasClick: false,
  spacePanning: false,
  viewport: { x: 0, y: 0, zoom: 1 },
  showMinimap: true,
  marquee: null,
  clipboard: null,
};

const MIN_ZOOM = 0.1;
const MAX_ZOOM = 2.5;
const ZOOM_STEP = 0.1;
const NODE_WIDTH = 216;
const NODE_HEIGHT = 90;
const FIT_PADDING = 80;

const defaultCatalog = [
  { id: "manual_trigger", name: "Manual Trigger", category: "Trigger", description: "Start a workflow manually.", params: { label: "Start" } },
  { id: "llm_chat", name: "AI Chat", category: "AI", description: "Send a prompt to local Ollama or an online API.", params: { provider: "ollama", model: "llama3.2", base_url: "http://127.0.0.1:11434", api_key: "", prompt: "{{input}}" } },
  { id: "http_request", name: "HTTP Request", category: "Action", description: "Make an outbound API call.", params: { method: "GET", url: "https://httpbin.org/json", body: "" } },
  { id: "condition", name: "IF Condition", category: "Logic", description: "Continue only when true.", params: { condition: "true" } },
  { id: "switch", name: "Switch", category: "Logic", description: "Select a branch value.", params: { value: "input", cases: "default" } },
  { id: "noop", name: "No Operation", category: "Logic", description: "Pass data through.", params: {} },
  { id: "stop_error", name: "Stop And Error", category: "Logic", description: "Stop with an error.", params: { message: "Workflow stopped" } },
  { id: "set_data", name: "Set Data", category: "Transform", description: "Set a JSON field.", params: { field: "value", value: "hello" } },
  { id: "filter_items", name: "Filter Items", category: "Transform", description: "Filter list items.", params: { condition: "true" } },
  { id: "sort_items", name: "Sort Items", category: "Transform", description: "Sort list items.", params: { field: "id", reverse: "false" } },
  { id: "limit_items", name: "Limit Items", category: "Transform", description: "Limit list length.", params: { count: "10" } },
  { id: "code", name: "Code", category: "Transform", description: "Evaluate a safe expression.", params: { expression: "input" } },
];

function uid(prefix) {
  return `${prefix}_${crypto.randomUUID().slice(0, 8)}`;
}

function activeProject() {
  return state.projects.find((project) => project.id === state.activeProjectId);
}

function selectedNode() {
  const project = activeProject();
  return project?.nodes.find((node) => node.id === state.selectedNodeId);
}

function selectedNodes() {
  const project = activeProject();
  if (!project) return [];
  if (!state.selectedNodeIds.length && state.selectedNodeId) {
    return project.nodes.filter((node) => node.id === state.selectedNodeId);
  }
  return project.nodes.filter((node) => state.selectedNodeIds.includes(node.id));
}

function api(path, options = {}) {
  return fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  }).then((response) => {
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    return response.json();
  });
}

function createProject(name) {
  return { id: uid("project"), name, nodes: [], edges: [] };
}

function createSampleProject() {
  const project = createProject("Sample Automation");
  project.nodes = [
    {
      id: uid("manual_trigger"),
      type: "manual_trigger",
      label: "Start",
      category: "Trigger",
      description: "Start a workflow manually.",
      params: {},
      x: 340,
      y: 100,
    },
    {
      id: uid("transform"),
      type: "transform",
      label: "Prepare Data",
      category: "Logic",
      description: "Pass the trigger payload forward.",
      params: { expression: "input" },
      x: 610,
      y: 100,
    },
    {
      id: uid("file_write"),
      type: "file_write",
      label: "Download Result File",
      category: "Action",
      description: "Save workflow output locally.",
      params: { path: ".chandu-studio/sample-output.json" },
      x: 880,
      y: 100,
    },
  ];
  project.edges = [
    { id: uid("edge"), source: project.nodes[0].id, target: project.nodes[1].id },
    { id: uid("edge"), source: project.nodes[1].id, target: project.nodes[2].id },
  ];
  return project;
}

function init() {
  const cached = JSON.parse(localStorage.getItem("chandu-studio-workspace") || "null");
  const aiSettings = JSON.parse(localStorage.getItem("chandu-studio-ai-settings") || "null");
  state.projects = cached?.projects?.length ? cached.projects : [createProject("Project 1")];
  state.activeProjectId = cached?.activeProjectId || state.projects[0].id;
  state.aiSettings = { ...state.aiSettings, ...(aiSettings || {}) };
  state.selectedNodeIds = state.selectedNodeId ? [state.selectedNodeId] : [];
  render();
  loadCatalog();
  loadProjects();
  loadExecutions();
}

function persistAiSettings() {
  localStorage.setItem("chandu-studio-ai-settings", JSON.stringify(state.aiSettings));
}

async function loadCatalog() {
  try {
    const result = await api("/node-catalog");
    state.catalog = result.nodes || defaultCatalog;
  } catch {
    state.catalog = defaultCatalog;
    state.logs = ["Local API is still starting. Using the built-in node catalog for now."];
  }
  render();
}

async function loadProjects() {
  try {
    const workspace = await api("/projects");
    if (workspace.projects?.length) {
      state.projects = workspace.projects;
      state.activeProjectId = workspace.activeProjectId || workspace.projects[0].id;
      state.selectedNodeId = activeProject()?.nodes?.[0]?.id || null;
      state.selectedNodeIds = state.selectedNodeId ? [state.selectedNodeId] : [];
      render();
    }
  } catch {
    persistWorkspace();
  }
}

function persistWorkspace() {
  const workspace = { projects: state.projects, activeProjectId: state.activeProjectId };
  localStorage.setItem("chandu-studio-workspace", JSON.stringify(workspace));
  api("/projects", { method: "POST", body: JSON.stringify(workspace) }).catch(() => {});
}

async function loadExecutions() {
  try {
    const result = await api("/executions");
    state.executions = result.executions || [];
    renderHistory();
  } catch {
    state.executions = [];
  }
}

function addNode(template) {
  const project = activeProject();
  const index = project.nodes.length;
  const node = {
    id: uid(template.id),
    type: template.id,
    label: template.name,
    category: template.category,
    description: template.description,
    params: { ...(template.params || {}) },
    x: 340 + (index % 3) * 260,
    y: 100 + Math.floor(index / 3) * 150,
  };
  project.nodes.push(node);
  if (project.nodes.length > 1) {
    const previous = project.nodes[project.nodes.length - 2];
    project.edges.push({ id: uid("edge"), source: previous.id, target: node.id });
  }
  state.selectedNodeId = node.id;
  state.selectedNodeIds = [node.id];
  persistWorkspace();
  render();
}

function addSampleProject() {
  const project = createSampleProject();
  state.projects.push(project);
  state.activeProjectId = project.id;
  state.selectedNodeId = project.nodes[0].id;
  state.selectedNodeIds = [project.nodes[0].id];
  persistWorkspace();
  render();
}

function updateSelected(patch) {
  const node = selectedNode();
  if (!node) return;
  Object.assign(node, patch);
  persistWorkspace();
  renderCanvas();
}

function updateParam(key, value) {
  const node = selectedNode();
  if (!node) return;
  node.params[key] = value;
  persistWorkspace();
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function canvasPointToWorld(clientX, clientY) {
  const canvas = document.querySelector("#canvas");
  if (!canvas) return { x: 0, y: 0 };
  const rect = canvas.getBoundingClientRect();
  return {
    x: (clientX - rect.left - state.viewport.x) / state.viewport.zoom,
    y: (clientY - rect.top - state.viewport.y) / state.viewport.zoom,
  };
}

function setSelection(ids, primaryId = null) {
  state.selectedNodeIds = ids;
  state.selectedNodeId = primaryId || ids[0] || null;
}

function toggleSelection(id) {
  if (state.selectedNodeIds.includes(id)) {
    state.selectedNodeIds = state.selectedNodeIds.filter((item) => item !== id);
    if (state.selectedNodeId === id) {
      state.selectedNodeId = state.selectedNodeIds[0] || null;
    }
  } else {
    state.selectedNodeIds = [...state.selectedNodeIds, id];
    state.selectedNodeId = id;
  }
}

function clearSelection() {
  state.selectedNodeId = null;
  state.selectedNodeIds = [];
}

function startMarquee(event) {
  const canvas = document.querySelector("#canvas");
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  state.marquee = {
    startClientX: event.clientX,
    startClientY: event.clientY,
    rectLeft: rect.left,
    rectTop: rect.top,
  };
  updateMarquee(event);
}

function updateMarquee(event) {
  if (!state.marquee) return;
  const overlay = document.querySelector("#selection-rect");
  if (!overlay) return;
  const startX = state.marquee.startClientX - state.marquee.rectLeft;
  const startY = state.marquee.startClientY - state.marquee.rectTop;
  const currentX = event.clientX - state.marquee.rectLeft;
  const currentY = event.clientY - state.marquee.rectTop;
  const left = Math.min(startX, currentX);
  const top = Math.min(startY, currentY);
  const width = Math.abs(currentX - startX);
  const height = Math.abs(currentY - startY);
  overlay.style.left = `${left}px`;
  overlay.style.top = `${top}px`;
  overlay.style.width = `${width}px`;
  overlay.style.height = `${height}px`;
  overlay.classList.add("active");
}

function finishMarquee(event, additive) {
  if (!state.marquee) return;
  const overlay = document.querySelector("#selection-rect");
  if (overlay) overlay.classList.remove("active");
  const start = canvasPointToWorld(state.marquee.startClientX, state.marquee.startClientY);
  const end = canvasPointToWorld(event.clientX, event.clientY);
  const minX = Math.min(start.x, end.x);
  const minY = Math.min(start.y, end.y);
  const maxX = Math.max(start.x, end.x);
  const maxY = Math.max(start.y, end.y);
  const project = activeProject();
  const hits = project.nodes.filter((node) => {
    const nodeMinX = node.x;
    const nodeMinY = node.y;
    const nodeMaxX = node.x + NODE_WIDTH;
    const nodeMaxY = node.y + NODE_HEIGHT;
    return nodeMinX <= maxX && nodeMaxX >= minX && nodeMinY <= maxY && nodeMaxY >= minY;
  }).map((node) => node.id);
  if (additive) {
    const merged = Array.from(new Set([...state.selectedNodeIds, ...hits]));
    setSelection(merged, merged[0] || null);
  } else {
    setSelection(hits, hits[0] || null);
  }
  state.marquee = null;
  render();
}

function isTypingTarget(target) {
  if (!target) return false;
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
}

function copySelection() {
  const project = activeProject();
  const ids = state.selectedNodeIds.length ? state.selectedNodeIds : (state.selectedNodeId ? [state.selectedNodeId] : []);
  if (!project || !ids.length) return;
  const nodes = project.nodes.filter((node) => ids.includes(node.id));
  const edges = project.edges.filter((edge) => ids.includes(edge.source) && ids.includes(edge.target));
  state.clipboard = {
    nodes: JSON.parse(JSON.stringify(nodes)),
    edges: JSON.parse(JSON.stringify(edges)),
    offset: 0,
  };
}

function pasteSelection() {
  const project = activeProject();
  if (!project || !state.clipboard?.nodes?.length) return;
  state.clipboard.offset = (state.clipboard.offset || 0) + 24;
  const offset = state.clipboard.offset;
  const idMap = {};
  const newNodes = state.clipboard.nodes.map((node) => {
    const newId = uid(node.type || "node");
    idMap[node.id] = newId;
    return {
      ...node,
      id: newId,
      x: node.x + offset,
      y: node.y + offset,
    };
  });
  const newEdges = state.clipboard.edges.map((edge) => ({
    ...edge,
    id: uid("edge"),
    source: idMap[edge.source] || edge.source,
    target: idMap[edge.target] || edge.target,
  }));
  project.nodes.push(...newNodes);
  project.edges.push(...newEdges);
  setSelection(newNodes.map((node) => node.id), newNodes[0]?.id || null);
  persistWorkspace();
  render();
}

function updateCanvasTransform() {
  const canvas = document.querySelector("#canvas");
  const viewport = document.querySelector("#canvas-viewport");
  if (!canvas || !viewport) return;
  const { x, y, zoom } = state.viewport;
  viewport.style.transform = `translate(${x}px, ${y}px) scale(${zoom})`;
  const gridSize = 26 * zoom;
  canvas.style.backgroundSize = `${gridSize}px ${gridSize}px, 100% 100%`;
  canvas.style.backgroundPosition = `${x}px ${y}px, 0 0`;
  setCanvasLod(zoom);
  updateZoomLabel();
  updateMinimap();
}

function setCanvasLod(zoom) {
  const canvas = document.querySelector("#canvas");
  if (!canvas) return;
  let lod = "default";
  if (zoom < 0.4) lod = "far";
  else if (zoom < 0.7) lod = "overview";
  else if (zoom < 0.9) lod = "normal";
  else if (zoom < 1.2) lod = "default";
  else if (zoom < 2) lod = "close";
  else lod = "zoomed";
  canvas.dataset.lod = lod;
}

function nodePreview(node) {
  const entries = Object.entries(node.params || {}).slice(0, 3);
  if (!entries.length) return "No data";
  return entries.map(([key, value]) => `${key}: ${String(value).slice(0, 24)}`).join(" · ");
}

function projectBounds(project) {
  if (!project?.nodes?.length) {
    return { minX: 0, minY: 0, maxX: NODE_WIDTH, maxY: NODE_HEIGHT };
  }
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  project.nodes.forEach((node) => {
    minX = Math.min(minX, node.x);
    minY = Math.min(minY, node.y);
    maxX = Math.max(maxX, node.x + NODE_WIDTH);
    maxY = Math.max(maxY, node.y + NODE_HEIGHT);
  });
  return { minX, minY, maxX, maxY };
}

function fitView() {
  const canvas = document.querySelector("#canvas");
  const project = activeProject();
  if (!canvas || !project) return;
  const rect = canvas.getBoundingClientRect();
  const bounds = projectBounds(project);
  const width = Math.max(1, bounds.maxX - bounds.minX + FIT_PADDING * 2);
  const height = Math.max(1, bounds.maxY - bounds.minY + FIT_PADDING * 2);
  const zoom = clamp(Math.min(rect.width / width, rect.height / height), MIN_ZOOM, MAX_ZOOM);
  const centerX = bounds.minX + (bounds.maxX - bounds.minX) / 2;
  const centerY = bounds.minY + (bounds.maxY - bounds.minY) / 2;
  state.viewport = {
    x: rect.width / 2 - centerX * zoom,
    y: rect.height / 2 - centerY * zoom,
    zoom,
  };
  updateCanvasTransform();
}

function focusSelected() {
  const canvas = document.querySelector("#canvas");
  const node = selectedNode();
  if (!canvas || !node) return;
  const rect = canvas.getBoundingClientRect();
  const zoom = clamp(1.2, MIN_ZOOM, MAX_ZOOM);
  const centerX = node.x + NODE_WIDTH / 2;
  const centerY = node.y + NODE_HEIGHT / 2;
  state.viewport = {
    x: rect.width / 2 - centerX * zoom,
    y: rect.height / 2 - centerY * zoom,
    zoom,
  };
  updateCanvasTransform();
}

function updateZoomLabel() {
  const label = document.querySelector("#zoom-label");
  if (!label) return;
  label.textContent = `${Math.round(state.viewport.zoom * 100)}%`;
}

function toggleMinimap() {
  state.showMinimap = !state.showMinimap;
  const minimap = document.querySelector("#minimap");
  if (minimap) minimap.classList.toggle("hidden", !state.showMinimap);
}

function updateMinimap() {
  const minimap = document.querySelector("#minimap");
  const project = activeProject();
  const canvas = document.querySelector("#canvas");
  if (!minimap || !project || !canvas || !state.showMinimap) return;
  const bounds = projectBounds(project);
  const width = Math.max(1, bounds.maxX - bounds.minX);
  const height = Math.max(1, bounds.maxY - bounds.minY);
  const mapWidth = minimap.clientWidth;
  const mapHeight = minimap.clientHeight;
  if (!mapWidth || !mapHeight) return;
  const scale = Math.min(mapWidth / width, mapHeight / height);
  const offsetX = (mapWidth - width * scale) / 2 - bounds.minX * scale;
  const offsetY = (mapHeight - height * scale) / 2 - bounds.minY * scale;

  const rect = canvas.getBoundingClientRect();
  const viewX = (-state.viewport.x) / state.viewport.zoom;
  const viewY = (-state.viewport.y) / state.viewport.zoom;
  const viewW = rect.width / state.viewport.zoom;
  const viewH = rect.height / state.viewport.zoom;

  const nodes = project.nodes.map((node) => {
    const x = node.x * scale + offsetX;
    const y = node.y * scale + offsetY;
    const w = NODE_WIDTH * scale;
    const h = NODE_HEIGHT * scale;
    return `<rect class="minimap-node" x="${x}" y="${y}" width="${w}" height="${h}" />`;
  }).join("");

  const viewXScaled = viewX * scale + offsetX;
  const viewYScaled = viewY * scale + offsetY;
  const viewWScaled = viewW * scale;
  const viewHScaled = viewH * scale;

  minimap.innerHTML = `
    <svg class="minimap-svg" width="${mapWidth}" height="${mapHeight}">
      ${nodes}
      <rect class="minimap-viewport" x="${viewXScaled}" y="${viewYScaled}" width="${viewWScaled}" height="${viewHScaled}" />
    </svg>
  `;
}

function zoomAt(clientX, clientY, nextZoom) {
  const canvas = document.querySelector("#canvas");
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const { x, y, zoom } = state.viewport;
  const worldX = (clientX - rect.left - x) / zoom;
  const worldY = (clientY - rect.top - y) / zoom;
  const clampedZoom = clamp(nextZoom, MIN_ZOOM, MAX_ZOOM);
  const nextX = clientX - rect.left - worldX * clampedZoom;
  const nextY = clientY - rect.top - worldY * clampedZoom;
  state.viewport = { x: nextX, y: nextY, zoom: clampedZoom };
  updateCanvasTransform();
}

function zoomBy(delta, clientX, clientY) {
  zoomAt(clientX, clientY, state.viewport.zoom + delta);
}

function startPan(event) {
  const canvas = document.querySelector("#canvas");
  if (!canvas) return;
  canvas.classList.add("panning-active");
  state.panning = {
    startX: event.clientX,
    startY: event.clientY,
    originX: state.viewport.x,
    originY: state.viewport.y,
    pointerId: event.pointerId,
  };
  state.panMoved = false;
  event.preventDefault();
}

function onCanvasPointerDown(event) {
  if (event.button === 1 || (state.spacePanning && event.button === 0)) {
    startPan(event);
    return;
  }
  if (event.button === 0 && !state.spacePanning) {
    const targetNode = event.target.closest(".workflow-node");
    if (!targetNode) {
      startMarquee(event);
    }
  }
}

function onCanvasWheel(event) {
  const canvas = document.querySelector("#canvas");
  if (!canvas) return;
  event.preventDefault();
  const zoomFactor = Math.exp(-event.deltaY * 0.0012);
  zoomAt(event.clientX, event.clientY, state.viewport.zoom * zoomFactor);
}

function resetViewport() {
  state.viewport = { x: 0, y: 0, zoom: 1 };
  updateCanvasTransform();
}

function onKeyDown(event) {
  if (isTypingTarget(event.target)) return;
  if (event.code === "Space") {
    if (!state.spacePanning) {
      state.spacePanning = true;
      document.body.classList.add("panning");
    }
    event.preventDefault();
  }
  if (event.ctrlKey && (event.key === "a" || event.key === "A")) {
    const project = activeProject();
    if (project) {
      const ids = project.nodes.map((node) => node.id);
      setSelection(ids, ids[0] || null);
      render();
    }
    event.preventDefault();
  }
  if (event.ctrlKey && (event.key === "c" || event.key === "C")) {
    copySelection();
    event.preventDefault();
  }
  if (event.ctrlKey && (event.key === "v" || event.key === "V")) {
    pasteSelection();
    event.preventDefault();
  }
  if (event.ctrlKey && event.shiftKey && (event.key === "H" || event.key === "h")) {
    fitView();
    event.preventDefault();
  }
  if (event.ctrlKey && event.shiftKey && (event.key === "F" || event.key === "f")) {
    focusSelected();
    event.preventDefault();
  }
  if (event.key === "Delete" || event.key === "Backspace") {
    deleteSelected();
    event.preventDefault();
  }
  if (event.key === "Escape") {
    clearSelection();
    render();
    event.preventDefault();
  }
  if (event.key === "/" || event.key === "Tab") {
    const search = document.querySelector("#node-search");
    if (search) {
      search.focus();
      search.select();
    }
    event.preventDefault();
  }
  if (event.key === "+" || event.key === "=") {
    zoomBy(ZOOM_STEP, window.innerWidth / 2, window.innerHeight / 2);
    event.preventDefault();
  }
  if (event.key === "-") {
    zoomBy(-ZOOM_STEP, window.innerWidth / 2, window.innerHeight / 2);
    event.preventDefault();
  }
  if (event.key === "0") {
    resetViewport();
    event.preventDefault();
  }
}

function onKeyUp(event) {
  if (event.code === "Space") {
    state.spacePanning = false;
    document.body.classList.remove("panning");
  }
}

function deleteSelected() {
  const project = activeProject();
  const ids = state.selectedNodeIds.length ? state.selectedNodeIds : (state.selectedNodeId ? [state.selectedNodeId] : []);
  if (!ids.length) return;
  project.nodes = project.nodes.filter((node) => !ids.includes(node.id));
  project.edges = project.edges.filter((edge) => !ids.includes(edge.source) && !ids.includes(edge.target));
  clearSelection();
  persistWorkspace();
  render();
}

async function runWorkflow() {
  const project = activeProject();
  state.logs = ["Starting local workflow..."];
  state.output = null;
  state.nodeStatus = {};
  render();
  try {
    const result = await api("/run-workflow", {
      method: "POST",
      body: JSON.stringify({ workflow: project }),
    });
    state.logs = result.logs || [];
    state.output = result.output || result;
    state.nodeStatus = Object.fromEntries((result.output?.steps || []).map((step) => [step.agent, step.status]));
    await loadExecutions();
  } catch (error) {
    state.logs = [`Run failed: ${error.message}`];
  }
  render();
}

async function saveWorkflow() {
  try {
    persistWorkspace();
    await api("/save-workflow", {
      method: "POST",
      body: JSON.stringify({ workflow: activeProject() }),
    });
    state.logs = ["Workflow saved to .chandu-studio/workflow.json"];
  } catch (error) {
    state.logs = [`Save failed: ${error.message}`];
  }
  render();
}

async function loadWorkflow() {
  try {
    const result = await api("/load-workflow");
    if (result.workflow) {
      const project = result.workflow;
      project.id = project.id || uid("project");
      state.projects = [project];
      state.activeProjectId = project.id;
      state.selectedNodeId = project.nodes?.[0]?.id || null;
      state.selectedNodeIds = state.selectedNodeId ? [state.selectedNodeId] : [];
      state.logs = ["Workflow loaded."];
      persistWorkspace();
    } else {
      state.logs = ["No saved workflow found yet."];
    }
  } catch (error) {
    state.logs = [`Load failed: ${error.message}`];
  }
  render();
}

function exportWorkflow() {
  const project = activeProject();
  downloadJson(project, `${slug(project.name)}-workflow.json`);
}

function exportWorkspace() {
  downloadJson({ projects: state.projects, activeProjectId: state.activeProjectId }, "chandu-studio-workspace.json");
}

function downloadJson(payload, filename) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function importWorkflowFile(file) {
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const payload = JSON.parse(reader.result);
      const importedProjects = payload.projects?.length ? payload.projects : [payload];
      importedProjects.forEach((project) => {
        project.id = project.id || uid("project");
        project.name = project.name || `Imported ${state.projects.length + 1}`;
        project.nodes = project.nodes || [];
        project.edges = project.edges || [];
        const existingIndex = state.projects.findIndex((item) => item.id === project.id);
        if (existingIndex >= 0) {
          state.projects[existingIndex] = project;
        } else {
          state.projects.push(project);
        }
      });
      state.activeProjectId = payload.activeProjectId || importedProjects[0].id;
      state.selectedNodeId = activeProject()?.nodes?.[0]?.id || null;
      state.selectedNodeIds = state.selectedNodeId ? [state.selectedNodeId] : [];
      state.logs = [`Imported ${importedProjects.length} project${importedProjects.length === 1 ? "" : "s"}.`];
      persistWorkspace();
      render();
    } catch (error) {
      state.logs = [`Import failed: ${error.message}`];
      render();
    }
  };
  reader.readAsText(file);
}

function renameProject() {
  const project = activeProject();
  const name = prompt("Project name", project.name);
  if (!name?.trim()) return;
  project.name = name.trim();
  persistWorkspace();
  render();
}

function duplicateProject() {
  const project = JSON.parse(JSON.stringify(activeProject()));
  project.id = uid("project");
  project.name = `${project.name} Copy`;
  project.nodes = project.nodes.map((node) => ({ ...node, id: `${node.id}_copy` }));
  const idMap = Object.fromEntries(activeProject().nodes.map((node, index) => [node.id, project.nodes[index].id]));
  project.edges = project.edges.map((edge) => ({
    ...edge,
    id: uid("edge"),
    source: idMap[edge.source] || edge.source,
    target: idMap[edge.target] || edge.target,
  }));
  state.projects.push(project);
  state.activeProjectId = project.id;
  state.selectedNodeId = null;
  state.selectedNodeIds = [];
  persistWorkspace();
  render();
}

function deleteProject() {
  if (state.projects.length === 1) {
    state.logs = ["Keep at least one project in the workspace."];
    render();
    return;
  }
  const project = activeProject();
  if (!confirm(`Delete ${project.name}?`)) return;
  state.projects = state.projects.filter((item) => item.id !== project.id);
  state.activeProjectId = state.projects[0].id;
  state.selectedNodeId = null;
  state.selectedNodeIds = [];
  persistWorkspace();
  render();
}

async function sendChat() {
  const input = document.querySelector("#chat-input");
  const message = input.value.trim();
  if (!message) return;
  state.chatReply = "Thinking...";
  render();
  try {
    const result = await api("/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        provider: state.aiSettings.provider,
        model: state.aiSettings.model,
        base_url: state.aiSettings.baseUrl,
        api_key: state.aiSettings.apiKey,
      }),
    });
    state.chatReply = result.result?.chat_response?.reply || "No reply returned.";
  } catch (error) {
    state.chatReply = `Chat failed: ${error.message}`;
  }
  render();
}

function updateAiSetting(key, value) {
  state.aiSettings[key] = value;
  persistAiSettings();
}

function startDrag(event, nodeId) {
  if (event.button === 1 || state.spacePanning) return;
  const node = activeProject().nodes.find((item) => item.id === nodeId);
  const canvas = document.querySelector("#canvas");
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const worldX = (event.clientX - rect.left - state.viewport.x) / state.viewport.zoom;
  const worldY = (event.clientY - rect.top - state.viewport.y) / state.viewport.zoom;
  state.dragging = {
    nodeId,
    offsetX: worldX - node.x,
    offsetY: worldY - node.y,
  };
}

function onPointerMove(event) {
  if (state.panning) {
    const dx = event.clientX - state.panning.startX;
    const dy = event.clientY - state.panning.startY;
    state.viewport = {
      ...state.viewport,
      x: state.panning.originX + dx,
      y: state.panning.originY + dy,
    };
    if (Math.abs(dx) > 2 || Math.abs(dy) > 2) state.panMoved = true;
    updateCanvasTransform();
    return;
  }
  if (state.marquee) {
    updateMarquee(event);
    return;
  }
  if (!state.dragging) return;
  const canvas = document.querySelector("#canvas");
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const worldX = (event.clientX - rect.left - state.viewport.x) / state.viewport.zoom;
  const worldY = (event.clientY - rect.top - state.viewport.y) / state.viewport.zoom;
  const node = activeProject().nodes.find((item) => item.id === state.dragging.nodeId);
  node.x = Math.max(8, worldX - state.dragging.offsetX);
  node.y = Math.max(8, worldY - state.dragging.offsetY);
  renderCanvas();
}

function onPointerUp(event) {
  if (state.dragging) persistWorkspace();
  state.dragging = null;
  if (state.marquee) {
    finishMarquee(event, event.shiftKey);
  }
  if (state.panning) {
    const canvas = document.querySelector("#canvas");
    if (canvas) canvas.classList.remove("panning-active");
    state.panning = null;
    state.suppressCanvasClick = state.panMoved;
  }
}

function connectFromSelection(targetId) {
  const project = activeProject();
  const sourceId = state.selectedNodeId || state.selectedNodeIds[0];
  if (!sourceId || sourceId === targetId) return;
  const exists = project.edges.some((edge) => edge.source === sourceId && edge.target === targetId);
  if (!exists) project.edges.push({ id: uid("edge"), source: sourceId, target: targetId });
  persistWorkspace();
  render();
}

function render() {
  const project = activeProject();
  const projectCount = state.projects.length;
  const nodeCount = project?.nodes?.length || 0;
  const edgeCount = project?.edges?.length || 0;
  document.querySelector("#app").innerHTML = `
    <main class="studio">
      <aside class="sidebar">
        <div class="sidebar-top">
          <div class="sidebar-brand">
            <span class="brand-mark">CS</span>
          </div>
          <nav class="sidebar-nav">
            <button class="sidebar-item active">Overview</button>
            <button class="sidebar-item">Personal</button>
            <button class="sidebar-item">Chat</button>
          </nav>
        </div>
        <div class="sidebar-bottom">
          <button class="sidebar-item">Templates</button>
          <button class="sidebar-item">Insights</button>
          <button class="sidebar-item">Help</button>
          <button class="sidebar-item">Settings</button>
        </div>
      </aside>
      <header class="topbar">
        <div class="brand"><span>Chandu Studio</span></div>
        <div class="topbar-center">
          <div class="project-tabs">
            ${state.projects.map((project) => `<button class="tab ${project.id === state.activeProjectId ? "active" : ""}" data-project="${project.id}">${escapeHtml(project.name)}</button>`).join("")}
            <button class="icon-button" id="new-project" title="New project">+</button>
          </div>
          <div class="workspace-meta">${projectCount} project${projectCount === 1 ? "" : "s"} · ${nodeCount} nodes · ${edgeCount} edges</div>
          <div class="top-tabs">
            <button class="top-tab ${state.activeTopTab === "editor" ? "active" : ""}" data-top-tab="editor">Editor</button>
            <button class="top-tab ${state.activeTopTab === "executions" ? "active" : ""}" data-top-tab="executions">Executions</button>
            <button class="top-tab ${state.activeTopTab === "evaluations" ? "active" : ""}" data-top-tab="evaluations">Evaluations</button>
          </div>
        </div>
        <div class="toolbar">
          <div class="toolbar-group">
            <button class="primary-button" id="run">Run</button>
            <button class="secondary-button" id="save">Save</button>
          </div>
          <div class="toolbar-group">
            <button class="secondary-button" id="load">Load</button>
            <button class="secondary-button" id="sample">Sample</button>
            <button class="secondary-button" id="rename">Rename</button>
            <button class="secondary-button" id="duplicate">Duplicate</button>
          </div>
          <div class="toolbar-group">
            <button class="secondary-button" id="export">Export</button>
            <button class="secondary-button" id="export-workspace">Export All</button>
            <button class="secondary-button" id="import">Import</button>
            <button class="danger-button compact-danger" id="delete-project">Delete</button>
          </div>
          <div class="top-actions">
            <button class="secondary-button">Publish</button>
            <div class="star-pill">Star <span>185k</span></div>
          </div>
          <input id="import-file" type="file" accept="application/json,.json" hidden />
        </div>
      </header>
      <aside class="palette">
        <div class="panel-title">Nodes</div>
        <input class="search" id="node-search" placeholder="Search nodes" />
        <div id="catalog"></div>
      </aside>
      <section class="canvas-shell">
        <div class="canvas" id="canvas"></div>
        <div class="canvas-controls">
          <button class="canvas-button" id="zoom-in" title="Zoom in">+</button>
          <button class="canvas-button" id="zoom-out" title="Zoom out">-</button>
          <button class="canvas-button" id="zoom-label" title="Zoom presets">100%</button>
          <button class="canvas-button" id="fit-view" title="Fit all">Fit</button>
          <button class="canvas-button" id="focus-node" title="Focus selected">Focus</button>
          <button class="canvas-button" id="toggle-minimap" title="Toggle minimap">Mini</button>
        </div>
        <div class="minimap ${state.showMinimap ? "" : "hidden"}" id="minimap"></div>
      </section>
      <aside class="inspector" id="inspector"></aside>
      <section class="bottom-panel">
        <div class="logs">
          <div class="section-head">Execution Log</div>
          <div class="logs-body">${formatLogs()}</div>
        </div>
        <div class="history">
          <div class="section-head">History</div>
          <div class="history-body" id="history"></div>
        </div>
        <div class="chat">
          <div class="section-head">AI Chat</div>
          <div class="chat-body">
            <div class="ai-settings">
              <label>
                Provider
                <select id="ai-provider">
                  <option value="local" ${state.aiSettings.provider === "local" ? "selected" : ""}>Local Placeholder</option>
                  <option value="ollama" ${state.aiSettings.provider === "ollama" ? "selected" : ""}>Ollama</option>
                  <option value="openai" ${state.aiSettings.provider === "openai" ? "selected" : ""}>OpenAI Compatible</option>
                </select>
              </label>
              <label>
                Model
                <input id="ai-model" value="${escapeAttr(state.aiSettings.model)}" placeholder="llama3.2 or gpt-4o-mini" />
              </label>
              <label>
                Base URL
                <input id="ai-base-url" value="${escapeAttr(state.aiSettings.baseUrl)}" placeholder="http://127.0.0.1:11434" />
              </label>
              <label>
                API Key
                <input id="ai-api-key" type="password" value="${escapeAttr(state.aiSettings.apiKey)}" placeholder="Only for online APIs" />
              </label>
            </div>
            <textarea id="chat-input" placeholder="Ask about this workflow"></textarea>
            <button class="primary-button" id="send-chat">Send</button>
            <div class="chat-reply">${escapeHtml(state.chatReply)}</div>
          </div>
        </div>
      </section>
    </main>
  `;

  bindShell();
  renderCatalog();
  renderCanvas();
  renderInspector();
  renderHistory();
}

function bindShell() {
  document.querySelectorAll("[data-project]").forEach((button) => {
    button.addEventListener("click", () => {
      state.activeProjectId = button.dataset.project;
      state.selectedNodeId = null;
      persistWorkspace();
      render();
    });
  });
  document.querySelector("#new-project").addEventListener("click", () => {
    const project = createProject(`Project ${state.projects.length + 1}`);
    state.projects.push(project);
    state.activeProjectId = project.id;
    persistWorkspace();
    render();
  });
  document.querySelector("#run").addEventListener("click", runWorkflow);
  document.querySelector("#save").addEventListener("click", saveWorkflow);
  document.querySelector("#load").addEventListener("click", loadWorkflow);
  document.querySelector("#sample").addEventListener("click", addSampleProject);
  document.querySelector("#rename").addEventListener("click", renameProject);
  document.querySelector("#duplicate").addEventListener("click", duplicateProject);
  document.querySelector("#delete-project").addEventListener("click", deleteProject);
  document.querySelector("#export").addEventListener("click", exportWorkflow);
  document.querySelector("#export-workspace").addEventListener("click", exportWorkspace);
  document.querySelector("#import").addEventListener("click", () => document.querySelector("#import-file").click());
  document.querySelector("#import-file").addEventListener("change", (event) => importWorkflowFile(event.target.files[0]));
  document.querySelector("#send-chat").addEventListener("click", sendChat);
  document.querySelector("#ai-provider").addEventListener("change", (event) => updateAiSetting("provider", event.target.value));
  document.querySelector("#ai-model").addEventListener("input", (event) => updateAiSetting("model", event.target.value));
  document.querySelector("#ai-base-url").addEventListener("input", (event) => updateAiSetting("baseUrl", event.target.value));
  document.querySelector("#ai-api-key").addEventListener("input", (event) => updateAiSetting("apiKey", event.target.value));
  document.querySelector("#node-search").addEventListener("input", renderCatalog);
  document.querySelector("#zoom-in").addEventListener("click", () => zoomBy(ZOOM_STEP, window.innerWidth / 2, window.innerHeight / 2));
  document.querySelector("#zoom-out").addEventListener("click", () => zoomBy(-ZOOM_STEP, window.innerWidth / 2, window.innerHeight / 2));
  const zoomLabel = document.querySelector("#zoom-label");
  if (zoomLabel) {
    zoomLabel.addEventListener("click", () => {
      const presets = [0.25, 0.5, 0.75, 1, 1.25, 1.5];
      const current = state.viewport.zoom;
      const next = presets.find((value) => value > current) || presets[0];
      zoomAt(window.innerWidth / 2, window.innerHeight / 2, next);
    });
  }
  document.querySelector("#fit-view").addEventListener("click", fitView);
  document.querySelector("#focus-node").addEventListener("click", focusSelected);
  document.querySelector("#toggle-minimap").addEventListener("click", toggleMinimap);
  document.querySelectorAll("[data-top-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      state.activeTopTab = button.dataset.topTab || "editor";
      render();
    });
  });
  const addFirst = document.querySelector("#add-first-step");
  if (addFirst) addFirst.addEventListener("click", focusNodeSearch);
}

function focusNodeSearch() {
  const input = document.querySelector("#node-search");
  if (!input) return;
  input.focus();
  input.select();
}

function renderCatalog() {
  const query = document.querySelector("#node-search")?.value?.toLowerCase() || "";
  const catalog = state.catalog.filter((item) => {
    return `${item.name} ${item.category} ${item.description}`.toLowerCase().includes(query);
  });
  document.querySelector("#catalog").innerHTML = catalog.map((item) => `
    <button class="node-card" data-node-template="${item.id}">
      <div class="node-card-title"><span class="node-icon">${iconFor(item.category)}</span>${escapeHtml(item.name)}</div>
      <div class="node-card-category">${escapeHtml(item.category)}</div>
      <div class="node-card-desc">${escapeHtml(item.description)}</div>
    </button>
  `).join("");
  document.querySelectorAll("[data-node-template]").forEach((button) => {
    button.addEventListener("click", () => addNode(state.catalog.find((item) => item.id === button.dataset.nodeTemplate)));
  });
}

function renderCanvas() {
  const project = activeProject();
  const canvas = document.querySelector("#canvas");
  if (!canvas || !project) return;
  const showEmpty = !project.nodes.length;
  const edges = project.edges.map((edge) => edgePath(project, edge)).join("");
  canvas.innerHTML = `
    <div class="canvas-viewport" id="canvas-viewport">
      <svg class="edges">${edges}</svg>
      ${showEmpty ? `
        <div class="empty-canvas">
          <button class="empty-add" id="add-first-step">+</button>
          <div class="empty-title">Add first step...</div>
        </div>
      ` : ""}
      ${project.nodes.map((node) => `
        <div class="workflow-node ${state.selectedNodeIds.includes(node.id) ? "selected" : ""} ${nodeRunClass(node)}" style="left:${node.x}px;top:${node.y}px" data-node="${node.id}">
          <div class="node-label"><span class="node-icon">${iconFor(node.category)}</span>${escapeHtml(node.label)}</div>
          <div class="node-type">${escapeHtml(node.category)} / ${escapeHtml(node.type)}</div>
          <div class="node-preview">${escapeHtml(nodePreview(node))}</div>
          <div class="ports"><span class="port">in</span><span class="port">out</span></div>
          <div class="port-labels"><span>Input</span><span>Output</span></div>
        </div>
      `).join("")}
    </div>
    <div class="selection-rect" id="selection-rect"></div>
  `;
  document.querySelectorAll("[data-node]").forEach((element) => {
    element.addEventListener("pointerdown", (event) => startDrag(event, element.dataset.node));
    element.addEventListener("click", (event) => {
      event.stopPropagation();
      if (event.shiftKey) {
        toggleSelection(element.dataset.node);
        render();
        return;
      }
      if (event.altKey && state.selectedNodeId && state.selectedNodeId !== element.dataset.node) {
        connectFromSelection(element.dataset.node);
        return;
      }
      setSelection([element.dataset.node], element.dataset.node);
      render();
    });
  });
  canvas.onpointerdown = onCanvasPointerDown;
  canvas.onwheel = onCanvasWheel;
  canvas.addEventListener("click", () => {
    if (state.suppressCanvasClick) {
      state.suppressCanvasClick = false;
      return;
    }
    clearSelection();
    render();
  });
  updateCanvasTransform();
  updateMinimap();
}

function renderInspector() {
  const node = selectedNode();
  const inspector = document.querySelector("#inspector");
  if (!node) {
    const count = state.selectedNodeIds.length;
    if (count > 1) {
      inspector.innerHTML = `<div class="panel-title">Inspector</div><div class="empty-state">${count} nodes selected. Use the toolbar or keyboard shortcuts to edit, copy, or delete.</div>`;
      return;
    }
    inspector.innerHTML = `<div class="panel-title">Inspector</div><div class="empty-state">Select a node to edit it. Shift-click to multi-select, Alt-click to connect.</div>`;
    return;
  }
  const params = Object.entries(node.params || {});
  inspector.innerHTML = `
    <div class="panel-title">Inspector</div>
    <div class="field"><label>Label</label><input id="node-label-input" value="${escapeAttr(node.label)}" /></div>
    <div class="field"><label>Type</label><input value="${escapeAttr(node.type)}" disabled /></div>
    ${params.map(([key, value]) => `
      <div class="field">
        <label>${escapeHtml(key)}</label>
        <textarea data-param="${escapeAttr(key)}">${escapeHtml(String(value))}</textarea>
      </div>
    `).join("")}
    <div class="inspector-actions">
      <button class="secondary-button" id="add-param">Add Param</button>
      <button class="danger-button" id="delete-node">Delete</button>
    </div>
  `;
  document.querySelector("#node-label-input").addEventListener("input", (event) => updateSelected({ label: event.target.value }));
  document.querySelectorAll("[data-param]").forEach((field) => {
    field.addEventListener("input", (event) => updateParam(field.dataset.param, event.target.value));
  });
  document.querySelector("#add-param").addEventListener("click", () => {
    const key = prompt("Parameter name");
    if (!key?.trim()) return;
    selectedNode().params[key.trim()] = "";
    persistWorkspace();
    render();
  });
  document.querySelector("#delete-node").addEventListener("click", deleteSelected);
}

function renderHistory() {
  const history = document.querySelector("#history");
  if (!history) return;
  history.innerHTML = state.executions.slice(0, 6).map((execution) => `
    <div class="history-item">
      <span class="status ${escapeAttr(execution.status)}">${escapeHtml(execution.status)}</span>
      <span>${new Date((execution.created_at || 0) * 1000).toLocaleString()}</span>
    </div>
  `).join("") || `<div class="history-empty">No runs yet.</div>`;
}

function edgePath(project, edge) {
  const source = project.nodes.find((node) => node.id === edge.source);
  const target = project.nodes.find((node) => node.id === edge.target);
  if (!source || !target) return "";
  const x1 = source.x + 210;
  const y1 = source.y + 40;
  const x2 = target.x;
  const y2 = target.y + 40;
  const mid = Math.max(60, Math.abs(x2 - x1) / 2);
  return `<path class="edge-path edge-flow" d="M ${x1} ${y1} C ${x1 + mid} ${y1}, ${x2 - mid} ${y2}, ${x2} ${y2}" />`;
}

function formatLogs() {
  const lines = [...state.logs];
  if (state.output) lines.push("", JSON.stringify(state.output, null, 2));
  return escapeHtml(lines.join("\n") || "Run a workflow to see logs here.");
}

function nodeRunClass(node) {
  return state.nodeStatus[node.id] || state.nodeStatus[node.type] || "";
}

function iconFor(category = "") {
  if (category === "Trigger") return "START";
  if (category === "AI") return "AI";
  if (category === "Logic") return "IF";
  return "STEP";
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  }[char]));
}

function escapeAttr(value) {
  return escapeHtml(value).replace(/`/g, "&#096;");
}

function slug(value) {
  return String(value || "workflow").replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").toLowerCase() || "workflow";
}

window.addEventListener("pointermove", onPointerMove);
window.addEventListener("pointerup", onPointerUp);
window.addEventListener("keydown", onKeyDown);
window.addEventListener("keyup", onKeyUp);
init();
