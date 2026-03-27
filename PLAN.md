# Agent Forge — Agentic Workflow Platform POC

## Context
POC agentic workflow platform hosted at `ringworks.io/agent-forge`, referenced in a blog series on Ringworks. Demonstrates three paradigms: multi-agent orchestration, visual workflow building, and task-based goal decomposition. Python/FastAPI, deployed alongside existing .NET Ringworks site.

## Phases

### Phase 1: Core Engine + Single Agent ✅
- [x] Init repo, pyproject.toml, requirements.txt, .gitignore, .env.example
- [x] app/config.py — pydantic-settings
- [x] app/core/message.py — message types
- [x] app/core/llm.py — LLM abstraction + OpenAI + Anthropic providers
- [x] app/core/tool.py — Tool base + registry
- [x] app/tools/calculator.py, text_analyzer.py — starter tools
- [x] app/core/agent.py — ReAct loop with streaming
- [x] app/core/memory.py — conversation buffer
- [x] app/main.py — FastAPI app with root_path="/agent-forge"
- [x] app/routers/agents.py — POST /api/agents/run
- [x] app/routers/ws.py — WebSocket streaming
- [x] Basic demo UI (static/index.html, js/app.js, js/ws-client.js)
- [x] Tests (14/14 passing)

### Phase 2: Multi-Agent Orchestration ✅
- [x] Pre-built agents: planner, researcher, writer, critic
- [x] app/engines/orchestrator.py — PipelineOrchestrator + SupervisorOrchestrator
- [x] Orchestration API endpoint (POST /api/agents/orchestrate) + WebSocket (/ws/orchestrate)
- [x] UI: orchestration tab with pipeline/supervisor mode toggle, color-coded agents
- [x] Tests (21/21 passing — 7 new orchestrator tests)

### Phase 3: Visual Workflow Builder ✅
- [x] app/database.py + app/models/db.py — SQLite async, Workflow + WorkflowRun tables
- [x] app/engines/workflow.py — DAG parse, topological sort, cycle detection, node execution
- [x] app/routers/workflows.py — full CRUD + run endpoints
- [x] Drawflow UI (workflow-builder.html + workflow-builder.js) — drag-and-drop, save/load, run with node highlighting
- [x] DB init on app startup via lifespan
- [x] Tests (29/29 passing — 8 new workflow tests)

### Phase 4: Task Decomposition ✅
- [x] TaskGoal model in db.py
- [x] app/agents/executor.py — generic step executor agent
- [x] app/engines/task_decomposer.py — plan-execute-replan loop, JSON plan parsing, context threading
- [x] app/routers/tasks.py — POST /api/tasks (submit + run), GET /api/tasks, GET /api/tasks/{id}
- [x] WebSocket /ws/task for streaming task events
- [x] UI: task tab with plan visualization, step status indicators, example prompts
- [x] Tests (37/37 passing — 8 new task decomposer tests)

### Phase 5: Polish + Deploy
- [x] Anthropic provider in llm.py
- [x] Rate limiting, error handling
- [x] CSS polish
- [x] GitHub Actions deploy workflow
- [x] Server setup docs (systemd, nginx)
- [x] README
- [ ] Deploy + smoke test

## Blog Series
1. "Building an Agent Engine from Scratch with Python and FastAPI" (Phase 1)
2. "Multi-Agent Orchestration: When One Agent Isn't Enough" (Phase 2)
3. "Building a Visual Agent Workflow Builder (No React Required)" (Phase 3)
4. "Goal-Driven Agents: From 'Write me a report' to Done" (Phase 4)
5. "Deploying Python Alongside .NET: FastAPI + Nginx + systemd" (Phase 5)
6. "Lessons from Building an Agent Platform" (optional retrospective)
