"""FastAPI application entry point. Run: uvicorn backend.main:app --reload"""

from fastapi import FastAPI

from backend.api.routes import references


def create_app() -> FastAPI:
    app = FastAPI(title="Reference Check API")
    app.include_router(references.router)
    return app


app = create_app()
