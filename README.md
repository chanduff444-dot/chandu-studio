# ⚡ Chandu Studio

> **A premium, local-first agentic workflow automation platform — built with black & gold.**

![Version](https://img.shields.io/badge/version-1.0.0-FFD700?style=for-the-badge&labelColor=0A0A0A)
![License](https://img.shields.io/badge/license-MIT-FFD700?style=for-the-badge&labelColor=0A0A0A)
![Status](https://img.shields.io/badge/status-In%20Development-FFD700?style=for-the-badge&labelColor=0A0A0A)
![Made By](https://img.shields.io/badge/made%20by-Chandu-FFD700?style=for-the-badge&labelColor=0A0A0A)

---

## 🖤 What is Chandu Studio?

**Chandu Studio** is a self-hosted, local-first visual workflow automation platform — similar to n8n, but built from scratch with a premium black & gold UI, AI-first architecture, and full agentic workflow support.

Automate anything. Connect everything. Run it all locally.

---

## ✨ Features

### 🎨 Visual Workflow Canvas
- Drag & drop node-based canvas (powered by React Flow)
- Zoom with **Level of Detail (LOD)** rendering — nodes reveal more info as you zoom in
- MiniMap for navigating large workflows
- Dot-grid dark canvas with animated gold edges
- Fit view, focus node, reset zoom controls
- Marquee multi-select, group nodes, sticky notes
- Full undo / redo support

### 🔷 Node System
- **Trigger Nodes** — Webhook, Schedule/Cron, Manual, Chat, Email, File Watcher
- **Action Nodes** — HTTP Request, Send Email, Write File, Database query
- **Logic Nodes** — IF, Switch, Merge, Loop, Wait, Stop & Error
- **Transform Nodes** — Set, Filter, Sort, Limit, Aggregate
- **Code Nodes** — Run JavaScript / Python inline
- **AI / Agent Nodes** — LLM calls, Tool use, Memory, RAG pipeline

### 🤖 AI & Agentic Workflows
- AI Agent node with autonomous ReAct loop (Reason → Act → Observe)
- Connect any LLM — OpenAI, Anthropic Claude, Gemini, or local Ollama models
- Short-term memory (buffer window) and long-term memory (vector store)
- RAG pipeline — load PDFs, CSVs, web pages into agent context
- Tool calling — agent dynamically picks and uses tools
- Human-in-the-loop pause and approval step

### ⚡ Execution Engine
- Manual run with live node-by-node output inspection
- Production mode — auto-triggered executions
- Queue-based parallel execution (Redis + BullMQ)
- Retry on failure with configurable attempts
- Execution timeout and kill controls
- Full execution history with input/output per node

### 🔐 Credential Manager
- AES-encrypted credential store
- OAuth2 flow support (Google, GitHub, etc.)
- API key and bearer token storage
- Per-user or shared credentials
- Credentials never exposed in logs or exports

### 👥 Multi-User Platform
- Email + password authentication
- Role-based access — Owner, Admin, Member
- Invite users by email
- Workflow sharing with permission control
- Personal and shared credential scopes

### 🌐 REST API
- Full REST API to manage workflows programmatically
- Trigger workflows via HTTP
- Fetch execution status and logs
- OpenAPI / Swagger documentation at `/api/docs`

### 🎛️ Workflow Management
- Create, edit, duplicate, delete workflows
- Activate / deactivate with a toggle
- Import / Export workflows as JSON
- Tags and folders for organisation
- Search workflows by name or tag
- Version history

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend Canvas** | React + React Flow (`@xyflow/react`) |
| **UI Framework** | Next.js 14 (App Router) |
| **Styling** | Tailwind CSS + CSS Variables |
| **Animations** | Framer Motion |
| **State Management** | Zustand |
| **Backend** | Node.js + Fastify |
| **Database** | PostgreSQL |
| **Job Queue** | Redis + BullMQ |
| **Auth** | JWT + bcrypt |
| **AI / LLM** | LangChain.js |
| **Vector Store** | Qdrant (local) |
| **Local LLM** | Ollama |
| **Packaging** | Docker + Docker Compose |

---

## 🎨 Design System

### Color Palette

```css
:root {
  --bg-base:       #0A0A0A;   /* Deep black background     */
  --bg-surface:    #111111;   /* Card / panel surface       */
  --bg-elevated:   #1A1A1A;   /* Elevated elements          */
  --border-subtle: #2A2A2A;   /* Subtle borders             */

  --gold-primary:  #FFD700;   /* Primary gold — CTAs        */
  --gold-deep:     #B8860B;   /* Deep gold — hover states   */
  --gold-soft:     #F5C842;   /* Soft gold — text accents   */
  --gold-muted:    #A07820;   /* Muted gold — secondary     */
  --gold-glow:     rgba(255, 215, 0, 0.25);
  --gold-glass:    rgba(255, 215, 0, 0.05);

  --text-primary:  #FFFFFF;
  --text-secondary:#AAAAAA;
  --text-muted:    #555555;

  --shadow-gold:   0 0 20px rgba(255, 215, 0, 0.3);
}
```

### Node States

| State | Visual |
|-------|--------|
| Default | Dark card, dim gold border |
| Hover | Gold border 100% + soft glow |
| Selected | Gold glow + thick border + handles |
| Running | Pulsing gold border animation |
| Success | Green left border flash |
| Error | Red border + shake animation |
| Disabled | 40% opacity, no glow |

---

## 🚀 Getting Started

### Prerequisites

- Node.js v18.10+
- Docker & Docker Compose
- Git

### Quick Start (Docker)

```bash
# 1. Clone the repository
git clone https://github.com/yourusername/chandu-studio.git
cd chandu-studio

# 2. Copy environment file
cp .env.example .env

# 3. Start all services
docker compose up -d

# 4. Open in browser
open http://localhost:3000
```

### Manual Setup

```bash
# Install dependencies
npm install

# Set up environment
cp .env.example .env

# Run database migrations
npm run db:migrate

# Start development server
npm run dev
```

---

## ⚙️ Environment Variables

```env
# App
APP_NAME=Chandu Studio
APP_URL=http://localhost:3000
PORT=3000

# Database
DATABASE_URL=postgresql://user:password@localhost:5432/chandustudio

# Redis
REDIS_URL=redis://localhost:6379

# Auth
JWT_SECRET=your-super-secret-jwt-key
ENCRYPTION_KEY=your-32-char-encryption-key

# AI (Optional — use Ollama for fully local)
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
OLLAMA_BASE_URL=http://localhost:11434

# Email (for invites)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your@email.com
SMTP_PASS=yourpassword
```

---

## 🗂️ Project Structure

```
chandu-studio/
├── apps/
│   ├── web/                  # Next.js frontend
│   │   ├── app/              # App router pages
│   │   ├── components/
│   │   │   ├── canvas/       # React Flow canvas
│   │   │   ├── nodes/        # Node components (LOD)
│   │   │   ├── sidebar/      # Left nav sidebar
│   │   │   └── ui/           # Shared UI components
│   │   └── styles/           # Global CSS + design tokens
│   └── api/                  # Fastify backend
│       ├── routes/           # REST API routes
│       ├── services/         # Business logic
│       ├── nodes/            # Node type definitions
│       ├── execution/        # Workflow runner engine
│       └── ai/               # LLM + agent integrations
├── packages/
│   ├── types/                # Shared TypeScript types
│   └── node-sdk/             # SDK for building custom nodes
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## ⌨️ Canvas Keyboard Shortcuts

| Shortcut | Action |
|---------|--------|
| `Ctrl + Scroll` | Zoom in / out |
| `Space + Drag` | Pan canvas |
| `Ctrl + Shift + H` | Fit all nodes to screen |
| `Ctrl + A` | Select all nodes |
| `Delete` | Delete selected node |
| `Ctrl + C / V` | Copy / Paste node |
| `Ctrl + Z / Y` | Undo / Redo |
| `Tab` or `/` | Open node search palette |
| `0` | Reset zoom to 100% |
| `Escape` | Deselect / Close panel |

---

## 🗺️ Roadmap

### Phase 1 — Core Canvas ✅
- [x] React Flow canvas setup
- [x] Black & Gold design system
- [x] Zoom LOD node rendering
- [x] MiniMap, Controls, Background
- [x] Trigger + HTTP Request + IF nodes

### Phase 2 — Execution Engine 🔄
- [ ] Workflow runner (sequential)
- [ ] Parallel execution with BullMQ
- [ ] Execution history + logs
- [ ] Retry on failure

### Phase 3 — Integrations 📦
- [ ] Credential manager
- [ ] 10 core integrations (Google, Slack, GitHub, etc.)
- [ ] HTTP Request node (generic connector)
- [ ] Webhook trigger

### Phase 4 — AI & Agents 🤖
- [ ] LLM node (OpenAI + Ollama)
- [ ] AI Agent node with ReAct loop
- [ ] Memory (buffer + vector store)
- [ ] RAG pipeline with document loader

### Phase 5 — Platform 🌐
- [ ] Multi-user auth
- [ ] Role-based access control
- [ ] REST API + Swagger docs
- [ ] Import / Export workflows
- [ ] Community node support

---

## 📦 Docker Compose Stack

```yaml
version: "3.8"
services:
  app:
    build: .
    ports:
      - "3000:3000"
    depends_on:
      - postgres
      - redis
    env_file: .env

  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: chandustudio
      POSTGRES_USER: chandu
      POSTGRES_PASSWORD: secret
    volumes:
      - pgdata:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    volumes:
      - redisdata:/data

  qdrant:
    image: qdrant/qdrant
    ports:
      - "6333:6333"
    volumes:
      - qdrantdata:/qdrant/storage

  ollama:
    image: ollama/ollama
    ports:
      - "11434:11434"
    volumes:
      - ollamadata:/root/.ollama

volumes:
  pgdata:
  redisdata:
  qdrantdata:
  ollamadata:
```

---

## 🤝 Contributing

Contributions, issues, and feature requests are welcome!

1. Fork the repository
2. Create your feature branch — `git checkout -b feature/amazing-feature`
3. Commit your changes — `git commit -m 'Add amazing feature'`
4. Push to branch — `git push origin feature/amazing-feature`
5. Open a Pull Request

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

## 👤 Author

**Chandu** — Building Chandu Studio from scratch, one node at a time.

> *"Automate everything. Own your data. Run it local."*

---

<div align="center">

**⭐ Star this repo if you find it useful!**

Made with 🖤 and ✨ by Chandu

</div>
