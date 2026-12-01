# Chandu Studio Roadmap

## Phase 1 - Core Workflow Builder (Completed)

- [x] Canvas zoom, pan, minimap, and better connection handles.
- [x] Undo, redo, copy, paste.
- [x] Manual trigger, webhook trigger, HTTP Request.
- [x] IF, Switch, Merge, Wait, Stop/Error, No-Op.
- [x] Execution runner with node-level input/output inspection.
- [x] Workflow CRUD, import/export, tags, search, activate/deactivate.

## Phase 2 - Data And Integrations (Completed)

- [x] JSON item pipeline compatible with n8n-style arrays of objects.
- [x] Set, Rename, Filter, Sort, Limit, Aggregate.
- [x] File read/write nodes.
- [x] Credential manager with encrypted API key storage.
- [x] First integrations: GitHub, Slack, Discord, Telegram, Notion, Airtable, SMTP, SQLite/PostgreSQL, plus HTTP Auth helpers.

## Phase 3 - AI And Agentic Workflows (Completed)

- [x] OpenAI-compatible LLM node.
- [x] Ollama local LLM node.
- [x] Agent node with tool use.
- [x] Memory node.
- [x] Document loader, text splitter, vector store, retrieval node.
- [x] ReAct-style loop with step logs.

## Phase 4 - Platform (Completed)

- [x] User accounts and roles.
- [x] REST API hardening and API tokens.
- [x] Scheduler/cron engine.
- [x] Webhook listener persistence.
- [x] Queue mode.
- [x] Docker packaging.

## Near Term (Completed)

- [x] Add workflow import from JSON.
- [x] Add clearer connection handles on nodes.
- [x] Add an execution detail drawer.
- [x] Add tests for each node runner.
- [x] Add node templates for common local automations.

## Integrations (Completed)

- [x] Ollama local chat.
- [x] OpenAI-compatible chat provider.
- [x] File read/write nodes.
- [x] HTTP auth helpers.
- [x] Scheduled triggers.
- [x] Webhook trigger server.

## Product Direction

- Keep the app local-first.
- Make project creation simple and durable.
- Let users build useful workflows before sign-in, cloud sync, or paid services exist.
- Treat n8n as inspiration, not a clone: fewer moving parts, easier local setup.
