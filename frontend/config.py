"""Flask configuration loaded from environment variables."""

import os


class Config:
    BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "dev-only-change-me")
    # The backend lets a local LLM search for one reference; that can take several minutes.
    LLM_CHECK_TIMEOUT_SECONDS = float(os.environ.get("LLM_CHECK_TIMEOUT_SECONDS", "900"))
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB", "20")) * 1024 * 1024
