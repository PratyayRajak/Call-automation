from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.runtime import resources
from app.routes import automation, calls, health, home, voice
from app.services.call_logs import init_call_logs_db


def create_app() -> FastAPI:
    init_call_logs_db(resources.settings.call_log_db_path)

    app = FastAPI(title="AI Caller System")
    app.mount("/static", StaticFiles(directory=str(resources.settings.static_dir)), name="static")

    app.include_router(home.router)
    app.include_router(calls.router)
    app.include_router(voice.router)
    app.include_router(automation.router)
    app.include_router(health.router)

    return app


app = create_app()
