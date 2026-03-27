# Agent Forge

An agentic workflow platform demonstrating three AI agent paradigms: **multi-agent orchestration**, **visual workflow building**, and **task-based goal decomposition**. Built with Python, FastAPI, and vanilla JavaScript.

![Python](https://img.shields.io/badge/python-3.11+-blue)
![FastAPI](https://img.shields.io/badge/fastapi-0.115+-green)
![License](https://img.shields.io/badge/license-MIT-gray)

## What It Does

Agent Forge is a proof-of-concept platform that explores how AI agents can collaborate, be visually composed, and autonomously decompose goals into executable plans.

### Four Modes

| Mode | Description |
|------|-------------|
| **Single Agent** | ReAct loop agent with tool use (calculator, text analysis) and streaming |
| **Multi-Agent** | Pipeline (sequential handoff) and Supervisor (delegation) orchestration patterns |
| **Workflow Builder** | Drag-and-drop visual DAG editor using Drawflow — connect agents, tools, and logic nodes |
| **Task Decomposer** | Goal-driven plan-execute-replan loop that breaks high-level goals into steps |

### Key Features

- **Dual LLM support** — OpenAI and Anthropic providers, switchable via config
- **Real-time streaming** — WebSocket endpoints for all modes, REST fallback
- **Visual workflows** — Drawflow-based DAG builder with topological execution, cycle detection
- **Persistent storage** — SQLite for workflows and task history
- **ReAct agent loop** — Tool calling with multi-step reasoning
- **Orchestration patterns** — Pipeline (researcher -> writer -> critic) and Supervisor (planner delegates to specialists)

## Quick Start

```bash
# Clone and enter the project
git clone https://github.com/markring/agent-forge.git
cd agent-forge

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Run the server
uvicorn app.main:app --reload
```

Open `http://localhost:8000/agent-forge` in your browser.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `openai` | `openai` or `anthropic` |
| `OPENAI_API_KEY` | — | Your OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model to use |
| `ANTHROPIC_API_KEY` | — | Your Anthropic API key |
| `ANTHROPIC_MODEL` | `claude-sonnet-4-20250514` | Anthropic model to use |
| `DATABASE_URL` | `sqlite+aiosqlite:///agent_forge.db` | Database connection string |

## Architecture

```
app/
  core/           # Agent engine: ReAct loop, LLM abstraction, tool system, memory
  agents/         # Pre-built agents: planner, researcher, writer, critic, executor
  engines/        # Orchestrator (pipeline/supervisor), workflow engine, task decomposer
  routers/        # FastAPI routes: agents, workflows, tasks, WebSocket
  models/         # Pydantic schemas + SQLAlchemy models
  tools/          # Calculator, text analyzer
  static/         # Demo UI (HTML + vanilla JS + Drawflow)
  middleware.py   # Rate limiting
  config.py       # Pydantic settings
  database.py     # Async SQLite setup
  main.py         # FastAPI app factory
```

## API

### REST Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/agents` | List available agents |
| `POST` | `/api/agents/run` | Run single agent |
| `POST` | `/api/agents/orchestrate` | Run multi-agent orchestration |
| `GET` | `/api/workflows` | List workflows |
| `POST` | `/api/workflows` | Create workflow |
| `POST` | `/api/workflows/{id}/run` | Execute a workflow |
| `POST` | `/api/tasks` | Submit a goal for task decomposition |
| `GET` | `/api/tasks` | List task history |

### WebSocket Endpoints

| Path | Description |
|------|-------------|
| `/ws/agent` | Streaming single agent |
| `/ws/orchestrate` | Streaming multi-agent orchestration |
| `/ws/task` | Streaming task decomposition |

## Testing

```bash
pip install -r requirements.txt  # includes pytest
pytest
```

37 tests covering the agent engine, orchestrator, workflow engine, and task decomposer.

## Deployment

See [docs/deploy.md](docs/deploy.md) for systemd + nginx setup to deploy alongside an existing site.

CI/CD is handled via GitHub Actions — tests run on every push, and deployment to the server triggers on merge to `main`.

## Blog Series

This project is the companion code for a blog series on [ringworks.io](https://ringworks.io):

1. Building an Agent Engine from Scratch with Python and FastAPI
2. Multi-Agent Orchestration: When One Agent Isn't Enough
3. Building a Visual Agent Workflow Builder (No React Required)
4. Goal-Driven Agents: From "Write me a report" to Done
5. Deploying Python Alongside .NET: FastAPI + Nginx + systemd

## License

MIT
