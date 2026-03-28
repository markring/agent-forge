import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.middleware import RateLimitMiddleware
from app.routers import agents, tasks, workflows, ws

logger = logging.getLogger("agent_forge")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Agent Forge",
        description="An agentic workflow platform — multi-agent orchestration, visual workflow builder, and task-based goal decomposition",
        version="0.1.0",
        root_path=settings.root_path,
        lifespan=lifespan,
    )

    app.add_middleware(RateLimitMiddleware, requests_per_minute=30)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    app.include_router(agents.router)
    app.include_router(workflows.router)
    app.include_router(tasks.router)
    app.include_router(ws.router)

    app.mount("/", StaticFiles(directory="app/static", html=True), name="static")

    return app


app = create_app()
