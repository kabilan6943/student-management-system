"""Application factory for the Student Management System."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask
from flask_cors import CORS

from .db import close_db, init_db
from .routes import bp

ROOT_DIR = Path(__file__).resolve().parent.parent


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(
        __name__,
        template_folder=str(ROOT_DIR / "templates"),
        static_folder=str(ROOT_DIR / "static"),
    )
    CORS(app)

    if test_config:
        app.config.update(test_config)

    seed = bool(app.config.get("SEED_DB", True))
    init_db(app, seed=seed)

    app.teardown_appcontext(close_db)
    app.register_blueprint(bp)
    return app
