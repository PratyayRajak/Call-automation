from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.runtime import resources
from app.routes import automation, calls, health, home, voice, lead_agent
from app.services.call_logs import init_call_logs_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_call_logs_db(resources.settings.call_log_db_path)
    resources.init_new_pipeline()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI Caller System — Ambitio Lead Agent",
        lifespan=lifespan
    )

    app.mount(
        "/static",
        StaticFiles(directory=str(resources.settings.static_dir)),
        name="static"
    )

    app.include_router(home.router)
    app.include_router(calls.router)
    app.include_router(voice.router)
    app.include_router(automation.router)
    app.include_router(health.router)
    app.include_router(lead_agent.router)

    return app


app = create_app()