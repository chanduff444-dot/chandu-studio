# Chandu Studio

> A self-hosted, local-first visual workflow automation platform with built-in AI and agentic workflow support. Build, run, and automate anything — without sending your data to the cloud.

---

## What is Chandu Studio?

Chandu Studio is an open-source workflow automation platform you run entirely on your own machine or server. It gives you a visual canvas where you connect nodes together to build automations — from simple scheduled tasks to complex multi-step AI agent workflows.

Think of it like n8n, but built from the ground up with AI-first design, a local LLM integration layer, and full agentic workflow capabilities baked in from day one.

**Core idea:** Every action in Chandu Studio is a node. You connect nodes together on a canvas to form a workflow. When a trigger fires, the workflow runs and data flows through each node in sequence.

---

## Why Chandu Studio?

- **Fully local** — your data never leaves your machine
- **AI-first** — AI agent workflows are a first-class feature, not an afterthought
- **Self-hosted** — you own everything, no subscription, no usage limits
- **Extensible** — write your own custom nodes and integrations
- **Open source** — free to use, modify, and contribute

---

## Features

### Visual Workflow Canvas

The heart of Chandu Studio is a drag-and-drop node canvas where you build workflows visually.

- Drag nodes from a sidebar palette and drop them onto the canvas
- Connect nodes by drawing edges from output ports to input ports
- Pan and zoom the canvas freely — scroll to zoom, middle-click to pan
- **Level of Detail rendering** — nodes show more information as you zoom in, collapse to compact blocks when zoomed out
- MiniMap in the corner so you can navigate large workflows easily
- Fit all nodes to screen, focus a specific node, or reset zoom with one click
- Select multiple nodes with a marquee drag, then move or delete them together
- Group related nodes into named, collapsible sections
- Add sticky notes anywhere on the canvas to document your workflow
- Full undo and redo for every canvas action
- Copy and paste nodes within or across workflows
- Auto-layout to automatically arrange messy workflows into a clean structure
- Alignment tools — align left, right, center, distribute spacing evenly

---

### Node System

Every action, trigger, and transformation is a node. Chandu Studio ships with the following built-in node types:

**Trigger Nodes** — these start a workflow
- Webhook — start a workflow when an HTTP request arrives
- Schedule / Cron — run a workflow on a timer (every hour, every day at 9am, etc.)
- Manual Trigger — run a workflow by clicking a button
- Chat Trigger — start a workflow from a chat message input
- Email Trigger — start when a new email arrives in an inbox
- File Watcher — start when a file in a folder is created or changed
- Database Trigger — start when a row is inserted or updated in a table

**Action Nodes** — these do things
- HTTP Request — call any REST API with GET, POST, PUT, DELETE
- Send Email — send an email via SMTP
- Write File — write data to a local file
- Read File — read a file from disk and pass its contents downstream
- Database Query — run a SQL query against PostgreSQL, MySQL, or SQLite
- Run Command — execute a shell command on the local machine

**Logic Nodes** — these control flow
- IF — branch the workflow based on a true/false condition
- Switch — route to one of multiple branches based on a value
- Merge — combine data from two or more branches into one
- Loop Over Items — iterate through an array and run nodes for each item
- Wait — pause the workflow for a set time or until a webhook is received
- Stop and Error — halt the workflow and throw a custom error message

**Transform Nodes** — these reshape data
- Set — add, update, or remove fields on the data object
- Filter — keep only items that match a condition, discard the rest
- Sort — reorder items by a field value
- Limit — take only the first N items
- Aggregate — group and summarize items (sum, count, average, etc.)
- Rename Keys — rename fields on the data object

**Code Nodes** — for custom logic
- JavaScript Node — write and run JavaScript inline, full access to the incoming data
- Python Node — write and run Python inline
- Expression builder — write dynamic values using `{{ $json.fieldName }}` syntax anywhere in node config

**AI and Agent Nodes** — for intelligent workflows
- LLM Node — send a prompt to any language model and get a response
- AI Agent Node — give the agent a goal and let it reason and act autonomously
- Memory Node — store and retrieve conversation history across runs
- Vector Store Node — save and search embeddings for RAG
- Document Loader — load PDFs, CSVs, text files, or web pages into context
- Text Splitter — chunk large documents into smaller pieces for embedding
- Embeddings Node — generate vector embeddings from text

---

### AI and Agentic Workflows

Chandu Studio is built for the age of AI automation. The AI Agent node implements a ReAct loop — the agent reasons about a goal, picks a tool, acts, observes the result, then reasons again until the goal is complete.

**Supported LLM providers**
- OpenAI (GPT-4o, GPT-4, GPT-3.5)
- Anthropic (Claude Sonnet, Claude Opus)
- Google (Gemini Pro, Gemini Flash)
- Ollama — run Llama 3, Mistral, Phi, Gemma, and others fully locally with no API key

**Agent capabilities**
- The agent can use any node in your workflow as a tool
- Tool calling — the LLM decides which tool to call and with what arguments
- Short-term memory — buffer window to remember recent messages in a session
- Long-term memory — vector store to persist and retrieve information across sessions
- RAG pipelines — load documents into a vector store and let the agent search them
- Human-in-the-loop — pause the workflow mid-execution and wait for a human to approve or provide input before continuing
- Multi-agent workflows — chain multiple agents together, each with their own tools and memory
- Fully local AI — when paired with Ollama and Qdrant, your entire AI pipeline runs on your own machine with zero external calls

---

### Integrations and Connectors

Chandu Studio connects to external services through integration nodes. Each integration handles authentication and exposes the service's actions as simple node configurations.

**Planned integrations**
- Google — Gmail, Google Drive, Google Sheets, Google Calendar
- Communication — Slack, Discord, Telegram, Microsoft Teams
- Developer tools — GitHub, GitLab, Jira, Linear, Notion
- Databases — PostgreSQL, MySQL, MongoDB, Redis, Airtable
- Storage — Dropbox, AWS S3
- Payments — Stripe, PayPal
- CRM — HubSpot, Salesforce
- HTTP Request node — connect to any API that is not built in

Custom integrations can be added by writing a custom node in TypeScript and dropping it into the custom nodes folder.

---

### Execution Engine

When a workflow runs, the execution engine processes each node in order, passing JSON data from one node to the next.

- Every node receives an array of JSON items and outputs an array of JSON items
- Parallel execution — multiple workflows can run at the same time using a job queue
- Queue mode — powered by Redis and BullMQ for reliable, scalable execution
- Retry on failure — configure a node or workflow to automatically retry if it fails
- Execution timeout — set a maximum run time before a workflow is forcefully stopped
- Partial execution — re-run a workflow starting from a specific node during testing
- Live execution view — watch data flow through each node in real time while a workflow runs

---

### Execution History and Logs

Every workflow run is recorded so you can inspect exactly what happened.

- View a list of all past executions with status, start time, and duration
- Click any execution to see the exact input and output data at every node
- Filter executions by workflow, status (success / failed / running / waiting), or date range
- See the full error message and stack trace for failed executions
- Auto-prune old executions after a configurable number of days to save disk space

---

### Credential Manager

Chandu Studio stores all API keys, tokens, and passwords in an encrypted credential store so you never paste secrets directly into node config fields.

- All credentials are encrypted with AES-256 before being stored in the database
- OAuth2 flow support — connect to Google, GitHub, and other OAuth providers through a guided browser flow
- Credentials are never written to execution logs or exported with workflows
- Credentials can be personal (only you) or shared with your team

---

### Workflow Management

- Create, edit, duplicate, and delete workflows
- Toggle a workflow on or off without deleting it
- Import a workflow from a JSON file
- Export any workflow as a JSON file to share or back up
- Organise workflows with tags and folders
- Search workflows by name or tag
- View version history and restore a previous version

---

### Multi-User Support

Chandu Studio supports multiple users on a single instance with role-based access control.

- User accounts with email and password login
- Roles — Owner, Admin, Member — each with different permissions
- Invite new users by email
- Share workflows with specific users or make them visible to the whole instance
- Share credentials with your team or keep them private
- Admins can manage users, credentials, and instance settings

---

### REST API

Everything you can do in the UI can also be done via the REST API.

- List, create, update, and delete workflows
- Activate or deactivate a workflow
- Trigger a webhook workflow programmatically
- Fetch the status and logs of a specific execution
- Manage credentials and users
- Full OpenAPI documentation available at `/api/docs`

---

### Custom Nodes

Extend Chandu Studio with your own node types.

- Write custom nodes in TypeScript using the Chandu Studio Node SDK
- Drop the built file into the custom nodes folder and it appears in the palette automatically
- Custom nodes support all the same features as built-in nodes — triggers, actions, credentials, expressions
- Share custom nodes as npm packages using the prefix `chandu-nodes-*`

---

## Architecture

```
  Browser
  ┌─────────────────────────────────────────────────────┐
  │  Canvas (React Flow)                                │
  │  Node Palette  │  Workflow Editor  │  Exec Logs     │
  └─────────────────────────────────────────────────────┘
                            │
                   HTTP / WebSocket
                            │
  API Server (Fastify + Node.js)
  ┌─────────────────────────────────────────────────────┐
  │  REST API  │  Webhook Receiver  │  Auth (JWT)       │
  │  Workflow Runner  │  BullMQ Job Queue Manager       │
  └─────────────────────────────────────────────────────┘
        │                 │                  │
   PostgreSQL           Redis             Qdrant
   (workflows,        (job queue,        (vector store
    executions,        cache)             for RAG)
    credentials,
    users)
                          │
                     Ollama (optional)
                     (fully local LLM)
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 14, React, TypeScript |
| Canvas | React Flow (`@xyflow/react`) |
| Styling | Tailwind CSS |
| Animations | Framer Motion |
| State | Zustand |
| Backend | Node.js, Fastify |
| Database | PostgreSQL |
| Job Queue | Redis + BullMQ |
| Auth | JWT + bcrypt |
| AI / Agents | LangChain.js |
| Vector Store | Qdrant |
| Local LLM | Ollama |
| Deployment | Docker + Docker Compose |

---

## Getting Started

### Requirements

- Docker and Docker Compose
- OR Node.js v18.10+ with PostgreSQL and Redis installed locally

### Start with Docker (recommended)

```bash
# Clone the repo
git clone https://github.com/yourusername/chandu-studio.git
cd chandu-studio

# Copy env file and fill in your values
cp .env.example .env

# Start all services
docker compose up -d

# Open the app
open http://localhost:3000
```

### Start without Docker

```bash
# Install dependencies
npm install

# Copy env file
cp .env.example .env

# Run database migrations
npm run db:migrate

# Start development server
npm run dev
```

The app will be available at `http://localhost:3000`.

---

## Environment Variables

```env
# Application
APP_NAME=Chandu Studio
APP_URL=http://localhost:3000
PORT=3000

# Database
DATABASE_URL=postgresql://user:password@localhost:5432/chandustudio

# Redis
REDIS_URL=redis://localhost:6379

# Security
JWT_SECRET=your-jwt-secret-here
ENCRYPTION_KEY=your-32-character-encryption-key

# LLM Providers (add only what you use)
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
OLLAMA_BASE_URL=http://localhost:11434

# Email (for user invitations)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASS=yourpassword

# Execution settings
EXECUTION_TIMEOUT_SECONDS=300
EXECUTION_DATA_PRUNE_DAYS=14
```

---

## Project Structure

```
chandu-studio/
├── apps/
│   ├── web/                        # Next.js frontend
│   │   ├── app/                    # App router pages
│   │   ├── components/
│   │   │   ├── canvas/             # React Flow canvas and controls
│   │   │   ├── nodes/              # Individual node components with LOD
│   │   │   ├── sidebar/            # Navigation and node palette
│   │   │   ├── editor/             # Node config panel (right sidebar)
│   │   │   └── ui/                 # Shared UI components
│   │   └── lib/                    # Hooks, utils, API client
│   │
│   └── api/                        # Fastify backend
│       ├── routes/                 # REST API route handlers
│       ├── services/               # Business logic layer
│       ├── execution/              # Workflow runner engine
│       ├── nodes/                  # Built-in node definitions
│       ├── queue/                  # BullMQ job queue setup
│       └── ai/                     # LLM and agent integrations
│
├── packages/
│   ├── types/                      # Shared TypeScript types
│   └── node-sdk/                   # SDK for writing custom nodes
│
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Roadmap

### Phase 1 — Canvas and Core Engine
- [x] Visual workflow canvas with pan, zoom, minimap, LOD rendering, undo/redo, copy/paste
- [x] Node palette with search (35 built-in nodes)
- [x] Manual trigger, live Webhook trigger (`/webhook/<path>`), Schedule/Cron trigger
- [x] HTTP Request (with Bearer/Basic/Header auth), IF/Switch graph branching, Set, Code, Wait, Stop/Error, No-Op nodes
- [x] Graph-aware workflow runner with true branching
- [x] Execution history with per-node input and output inspector

### Phase 2 — Data and Integrations
- [x] JSON data pipeline between all nodes
- [x] Rename Keys, Filter, Sort, Limit, Aggregate, Merge, Read/Write File nodes
- [x] Encrypted Credential Manager (Fernet AES + HMAC) with secret redaction
- [ ] OAuth2 flow for Google and GitHub
- [x] Core integrations (GitHub, Slack, Discord, Telegram, Notion, Airtable, SMTP, SQLite/PostgreSQL)
- [x] Import and export workflows as JSON

### Phase 3 — Execution at Scale
- [x] Local async job queue (`POST /workflows/{id}/enqueue`, `/jobs`)
- [ ] Redis and BullMQ distributed job queue
- [ ] Retry on failure
- [ ] Execution timeout
- [ ] Loop Over Items node
- [ ] Wait node with external resume via webhook
- [ ] Human-in-the-loop pause and approve step

### Phase 4 — AI and Agents
- [x] LLM node with OpenAI-compatible and Ollama local support
- [x] AI Agent node with ReAct loop, tool calling, and step logs
- [x] Session buffer memory and local vector store memory
- [x] Document Loader, Text Splitter, and Retrieval nodes
- [x] Persistent local Vector Store (offline TF-IDF + Ollama/OpenAI embeddings)
- [x] RAG pipeline workflow (`Chandu Studio Full-Stack Demo`)
- [ ] Multi-agent chaining

### Phase 5 — Platform and Teams
- [x] User accounts with email and password auth (`/auth/register`, `/auth/login`)
- [x] Role-based access control (`owner`, `admin`, `member`) & API tokens (`/auth/tokens`)
- [ ] Invite users by email
- [ ] Workflow and credential sharing
- [x] REST API with OpenAPI docs at `/docs`
- [x] Docker packaging (`Dockerfile` + `docker-compose.yml`)
- [ ] Custom node SDK and hot-loader
- [ ] Workflow version history
- [ ] Folders and tags for organisation

---

## Canvas Keyboard Shortcuts

| Shortcut | Action |
|---------|--------|
| `Ctrl + Scroll` | Zoom in and out |
| `Space + Drag` | Pan the canvas |
| `Ctrl + Shift + H` | Fit all nodes to screen |
| `Ctrl + A` | Select all nodes |
| `Delete` | Delete selected node or edge |
| `Ctrl + C / V` | Copy and paste nodes |
| `Ctrl + Z / Y` | Undo and redo |
| `Tab` or `/` | Open node search palette |
| `0` | Reset zoom to 100% |
| `Escape` | Deselect all or close panel |

---

## Contributing

Chandu Studio is in active development and contributions are welcome.

1. Fork the repository
2. Create a feature branch — `git checkout -b feature/your-feature`
3. Commit your changes — `git commit -m "add: your feature"`
4. Push to your fork — `git push origin feature/your-feature`
5. Open a pull request

For large changes please open an issue first to discuss the approach before writing code.

---

## License

MIT License — free to use, modify, and distribute. See [LICENSE](LICENSE) for details.

---

Built by Chandu — because every developer deserves a workflow platform they actually own.
