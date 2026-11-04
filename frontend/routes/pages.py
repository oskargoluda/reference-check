"""Server-rendered pages."""

from flask import Blueprint, current_app, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from frontend.services.backend_client import (
    BackendClient,
    BackendError,
    BackendUnavailableError,
)

bp = Blueprint("pages", __name__)


@bp.get("/")
def index() -> str:
    return render_template("index.html")


@bp.post("/")
def upload() -> tuple[str, int] | str:
    file = request.files.get("file")
    if file is None or not file.filename:
        return render_template("index.html", error="Choose a PDF file first."), 400

    client = BackendClient(current_app.config["BACKEND_URL"])
    try:
        result = client.extract_references(file.filename, file.read())
    except BackendUnavailableError as exc:
        return render_template("index.html", error=str(exc)), 502
    except BackendError as exc:
        return render_template("index.html", error=str(exc)), 400

    return render_template(
        "index.html",
        references=result.references,
        list_issues=result.issues,
        filename=file.filename,
    )


@bp.app_errorhandler(RequestEntityTooLarge)
def file_too_large(_: RequestEntityTooLarge) -> tuple[str, int]:
    return render_template("index.html", error="The file is too large."), 413
