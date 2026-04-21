const API = "http://127.0.0.1:8000";

const state = {
  projects: [],
  activeProjectId: null,
  catalog: [],
  selectedNodeId: null,
  nodeStatus: {},
  logs: [],
  output: null,
  executions: [],
  chatReply: "",
  aiSettings: {
    provider: "local",
    model: "llama3.2",
    baseUrl: "http://127.0.0.1:11434",
    apiKey: "",
  },
  dragging: null,
};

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
  persistWorkspace();
  render();
}

function addSampleProject() {
  const project = createSampleProject();
  state.projects.push(project);
  state.activeProjectId = project.id;
  state.selectedNodeId = project.nodes[0].id;
  persistWorkspace();
  render();
}

function updateSelected(patch) {
  Object.assign(selectedNode(), patch);
  persistWorkspace();
  renderCanvas();
}

function updateParam(key, value) {
  selectedNode().params[key] = value;
  persistWorkspace();
}

function deleteSelected() {
  const project = activeProject();
  const id = state.selectedNodeId;
  project.nodes = project.nodes.filter((node) => node.id !== id);
  project.edges = project.edges.filter((edge) => edge.source !== id && edge.target !== id);
  state.selectedNodeId = null;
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
  const node = activeProject().nodes.find((item) => item.id === nodeId);
  state.dragging = {
    nodeId,
    offsetX: event.clientX - node.x,
    offsetY: event.clientY - node.y,
  };
}

function onPointerMove(event) {
  if (!state.dragging) return;
  const node = activeProject().nodes.find((item) => item.id === state.dragging.nodeId);
  node.x = Math.max(8, event.clientX - state.dragging.offsetX);
  node.y = Math.max(8, event.clientY - state.dragging.offsetY - 54);
  renderCanvas();
}

function onPointerUp() {
  if (state.dragging) persistWorkspace();
  state.dragging = null;
}

function connectFromSelection(targetId) {
  const project = activeProject();
  const sourceId = state.selectedNodeId;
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
      <header class="topbar">
        <div class="brand"><span class="brand-mark">CS</span><span>Chandu Studio</span></div>
        <div class="workspace-tabs">
          <div class="project-tabs">
            ${state.projects.map((project) => `<button class="tab ${project.id === state.activeProjectId ? "active" : ""}" data-project="${project.id}">${escapeHtml(project.name)}</button>`).join("")}
            <button class="icon-button" id="new-project" title="New project">+</button>
          </div>
          <div class="workspace-meta">${projectCount} project${projectCount === 1 ? "" : "s"} · ${nodeCount} nodes · ${edgeCount} edges</div>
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
          <input id="import-file" type="file" accept="application/json,.json" hidden />
        </div>
      </header>
      <aside class="palette">
        <div class="panel-title">Nodes</div>
        <input class="search" id="node-search" placeholder="Search nodes" />
        <div id="catalog"></div>
      </aside>
      <section class="canvas-shell"><div class="canvas" id="canvas"></div></section>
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
  const edges = project.edges.map((edge) => edgePath(project, edge)).join("");
  canvas.innerHTML = `
    <svg class="edges">${edges}</svg>
    ${project.nodes.map((node) => `
      <div class="workflow-node ${node.id === state.selectedNodeId ? "selected" : ""} ${nodeRunClass(node)}" style="left:${node.x}px;top:${node.y}px" data-node="${node.id}">
        <div class="node-label"><span class="node-icon">${iconFor(node.category)}</span>${escapeHtml(node.label)}</div>
        <div class="node-type">${escapeHtml(node.category)} / ${escapeHtml(node.type)}</div>
        <div class="ports"><span class="port">in</span><span class="port">out</span></div>
      </div>
    `).join("")}
  `;
  document.querySelectorAll("[data-node]").forEach((element) => {
    element.addEventListener("pointerdown", (event) => startDrag(event, element.dataset.node));
    element.addEventListener("click", (event) => {
      event.stopPropagation();
      if (state.selectedNodeId && state.selectedNodeId !== element.dataset.node && event.shiftKey) {
        connectFromSelection(element.dataset.node);
      } else {
        state.selectedNodeId = element.dataset.node;
        render();
      }
    });
  });
  canvas.addEventListener("click", () => {
    state.selectedNodeId = null;
    render();
  });
}

function renderInspector() {
  const node = selectedNode();
  const inspector = document.querySelector("#inspector");
  if (!node) {
    inspector.innerHTML = `<div class="panel-title">Inspector</div><div class="empty-state">Select a node to edit it. Shift-click another node while one is selected to create a connection.</div>`;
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
  return `<path class="edge-path" d="M ${x1} ${y1} C ${x1 + mid} ${y1}, ${x2 - mid} ${y2}, ${x2} ${y2}" />`;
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
init();
