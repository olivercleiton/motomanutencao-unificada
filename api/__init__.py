"""Factory da aplicação Flask unificada."""
from datetime import timedelta

from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager

from .config import Config
from .models import db


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    # JWT válido por 30 dias.
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(days=30)
    if test_config:
        app.config.update(test_config)

    CORS(app)
    db.init_app(app)
    JWTManager(app)

    from .auth import auth_bp
    from .routes import api_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(api_bp, url_prefix="/api")

    with app.app_context():
        db.create_all()

    @app.route("/api", methods=["GET"])
    def api_index():
        return {
            "name": "MotoManutenção API",
            "version": "1.0.0",
            "health": "/api/health",
        }

    return app
