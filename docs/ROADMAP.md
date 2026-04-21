# Chandu Studio Roadmap

## Phase 1 - Core Workflow Builder

- Canvas zoom, pan, minimap, and better connection handles.
- Undo, redo, copy, paste.
- Manual trigger, webhook trigger, HTTP Request.
- IF, Switch, Merge, Wait, Stop/Error, No-Op.
- Execution runner with node-level input/output inspection.
- Workflow CRUD, import/export, tags, search, activate/deactivate.

## Phase 2 - Data And Integrations

- JSON item pipeline compatible with n8n-style arrays of objects.
- Set, Rename, Filter, Sort, Limit, Aggregate.
- File read/write nodes.
- Credential manager with encrypted API key storage.
- First integrations: GitHub, Gmail, Google Sheets, Slack, Discord, Telegram, Notion, Airtable, SMTP, PostgreSQL.

## Phase 3 - AI And Agentic Workflows

- OpenAI-compatible LLM node.
- Ollama local LLM node.
- Agent node with tool use.
- Memory node.
- Document loader, text splitter, vector store, retrieval node.
- ReAct-style loop with step logs.

## Phase 4 - Platform

- User accounts and roles.
- REST API hardening and API tokens.
- Scheduler/cron engine.
- Webhook listener persistence.
- Queue mode.
- Docker packaging.

## Near Term

- Add workflow import from JSON.
- Add clearer connection handles on nodes.
- Add an execution detail drawer.
- Add tests for each node runner.
- Add node templates for common local automations.

## Integrations

- Ollama local chat.
- OpenAI-compatible chat provider.
- File read/write nodes.
- HTTP auth helpers.
- Scheduled triggers.
- Webhook trigger server.

## Product Direction

- Keep the app local-first.
- Make project creation simple and durable.
- Let users build useful workflows before sign-in, cloud sync, or paid services exist.
- Treat n8n as inspiration, not a clone: fewer moving parts, easier local setup.
