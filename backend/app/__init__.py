from flask import Flask
from flask_cors import CORS
from config import get_config
from app.routes import admin_bp, assistant_bp, registration_bp
from app.utils.errors import register_error_handlers
from app.utils.logging_utils import get_logger


def create_app(env_name: str | None = None, config_override: dict | None = None) -> Flask:
    """Flask application factory for Event Registration, Admin Management, and FAQ Assistant."""
    cfg = get_config(env_name)

    app = Flask(__name__)
    app.config['DEBUG'] = cfg.DEBUG
    app.config['TESTING'] = cfg.TESTING
    app.config['DB_PARAMS'] = cfg.db_params()
    app.config['AI_PARAMS'] = cfg.ai_params()
    app.config['MAIL_PARAMS'] = cfg.mail_params()
    app.config['ADMIN_SESSION_COOKIE_NAME'] = cfg.ADMIN_SESSION_COOKIE_NAME
    app.config['ADMIN_SESSION_TTL_MINUTES'] = cfg.ADMIN_SESSION_TTL_MINUTES
    app.config['COOKIE_SECURE'] = cfg.COOKIE_SECURE
    app.config['COOKIE_SAMESITE'] = cfg.COOKIE_SAMESITE
    app.config['ASSISTANT_RATE_LIMIT_PER_MINUTE'] = cfg.ASSISTANT_RATE_LIMIT_PER_MINUTE
    app.config['MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE'] = (
        cfg.MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE
    )

    if config_override:
        app.config.update(config_override)

    CORS(
        app,
        resources={r'/api/*': {'origins': cfg.CORS_ORIGINS}},
        supports_credentials=True,
        methods=['GET', 'POST', 'PATCH', 'OPTIONS'],
        allow_headers=['Content-Type', 'Accept', 'X-CSRF-Token'],
    )

    logger = get_logger('event_registration')
    register_error_handlers(app, logger)
    app.register_blueprint(registration_bp)
    app.register_blueprint(assistant_bp)
    app.register_blueprint(admin_bp)

    return app
