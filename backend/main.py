"""FastAPI application entry point. Run: uvicorn backend.main:app --reload"""

from fastapi import FastAPI

from backend.api.routes import references, verification


def create_app() -> FastAPI:
    app = FastAPI(title="Reference Check API")
    app.include_router(references.router)
    app.include_router(verification.router)
    return app


app = create_app()
