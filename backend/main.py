"""FastAPI application entry point. Run: uvicorn backend.main:app --reload"""

import logging

from fastapi import FastAPI

from backend.api.routes import llm_check, references, verification
from backend.core.config import get_settings


def create_app() -> FastAPI:
    # Uvicorn configures only its own loggers; without this the app's INFO logs are dropped.
    logging.basicConfig(
        level=get_settings().log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = FastAPI(title="Reference Check API")
    app.include_router(references.router)
    app.include_router(verification.router)
    app.include_router(llm_check.router)
    return app


app = create_app()
