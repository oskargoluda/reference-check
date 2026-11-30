"""Server-rendered pages."""

from flask import Blueprint, Response, current_app, jsonify, render_template, request
from pydantic import ValidationError
from werkzeug.exceptions import NotFound, RequestEntityTooLarge

from frontend.services.backend_client import (
    BackendClient,
    BackendError,
    BackendUnavailableError,
    Reference,
)

bp = Blueprint("pages", __name__)

SOURCES = (
    {"name": "Crossref", "required": True},
    {"name": "OpenAlex", "required": False},
    {"name": "arXiv", "required": False},
    {"name": "ORCID", "required": False},
)


PAGE_TEMPLATE = "index.html"
DEBUG_PAGE_TEMPLATE = "debug.html"
NOT_FOUND_TEMPLATE = "404.html"
DEBUG_ENDPOINTS = {"pages.debug_index", "pages.debug_upload"}


@bp.get("/")
def index() -> str:
    return render_template(PAGE_TEMPLATE)


@bp.post("/")
def upload() -> tuple[str, int] | str:
    return _upload(PAGE_TEMPLATE)


@bp.get("/debug")
def debug_index() -> str:
    return render_template(DEBUG_PAGE_TEMPLATE)


@bp.post("/debug")
def debug_upload() -> tuple[str, int] | str:
    return _upload(DEBUG_PAGE_TEMPLATE)


def _upload(template: str) -> tuple[str, int] | str:
    file = request.files.get("file")
    if file is None or not file.filename:
        return render_template(template, error="Choose a PDF file first."), 400

    client = BackendClient(current_app.config["BACKEND_URL"])
    try:
        result = client.extract_references(file.filename, file.read())
    except BackendUnavailableError as exc:
        return render_template(template, error=str(exc)), 502
    except BackendError as exc:
        return render_template(template, error=str(exc)), 400

    return render_template(
        template,
        references=result.references,
        list_issues=result.issues,
        filename=file.filename,
        sources=SOURCES,
    )


@bp.post("/verify")
def verify() -> tuple[Response, int] | Response:
    """JSON proxy used by verify.js: the browser never talks to the backend directly."""
    try:
        reference = Reference.model_validate(request.get_json(silent=True))
    except ValidationError:
        return jsonify(error="Invalid reference."), 400

    client = BackendClient(current_app.config["BACKEND_URL"])
    try:
        result = client.verify_reference(reference, request.args.getlist("source"))
    except BackendUnavailableError as exc:
        return jsonify(error=str(exc)), 502
    except BackendError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(result.model_dump(mode="json"))


@bp.post("/llm-check")
def llm_check() -> tuple[Response, int] | Response:
    """JSON proxy used by llm_check.js, like /verify."""
    try:
        reference = Reference.model_validate(request.get_json(silent=True))
    except ValidationError:
        return jsonify(error="Invalid reference."), 400

    client = BackendClient(current_app.config["BACKEND_URL"])
    try:
        result = client.llm_check_reference(
            reference, current_app.config["LLM_CHECK_TIMEOUT_SECONDS"]
        )
    except BackendUnavailableError as exc:
        return jsonify(error=str(exc)), 502
    except BackendError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(result.model_dump(mode="json"))


@bp.app_errorhandler(RequestEntityTooLarge)
def file_too_large(_: RequestEntityTooLarge) -> tuple[str, int]:
    template = DEBUG_PAGE_TEMPLATE if request.endpoint in DEBUG_ENDPOINTS else PAGE_TEMPLATE
    return render_template(template, error="The file is too large."), 413


@bp.app_errorhandler(NotFound)
def page_not_found(_: NotFound) -> tuple[str, int]:
    return render_template(NOT_FOUND_TEMPLATE), 404
