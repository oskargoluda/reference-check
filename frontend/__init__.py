"""Flask frontend. Run: flask --app frontend run --debug --port 5000"""

from flask import Flask

from frontend.config import Config
from frontend.routes import pages


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    app.register_blueprint(pages.bp)
    return app
