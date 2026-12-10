import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / '.env')


class BaseConfig:
    """Base Flask & MySQL configuration loaded from environment variables."""

    DEBUG = os.getenv('FLASK_DEBUG', 'false').lower() == 'true'
    TESTING = False
    HOST = os.getenv('FLASK_HOST', '127.0.0.1')
    PORT = int(os.getenv('FLASK_PORT', '5001'))

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            'CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173'
        ).split(',')
        if origin.strip()
    ]

    MYSQL_HOST = os.getenv('MYSQL_HOST', '127.0.0.1')
    MYSQL_PORT = int(os.getenv('MYSQL_PORT', '3306'))
    MYSQL_USER = os.getenv('MYSQL_USER', '')
    MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD', '')
    MYSQL_DATABASE = os.getenv('MYSQL_DATABASE', 'event_registration_db')

    ADMIN_SESSION_COOKIE_NAME = os.getenv(
        'ADMIN_SESSION_COOKIE_NAME', 'eventflow_admin_session'
    )
    ADMIN_SESSION_TTL_MINUTES = int(os.getenv('ADMIN_SESSION_TTL_MINUTES', '480'))
    COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
    COOKIE_SAMESITE = os.getenv('COOKIE_SAMESITE', 'Lax')

    # Configurable AI Provider Settings (never hardcode API keys)
    AI_PROVIDER = os.getenv('AI_PROVIDER', 'gemini').strip().lower()
    AI_MODEL_NAME = os.getenv('AI_MODEL_NAME', 'gemini-3.5-flash-lite').strip()
    AI_API_KEY = (
        os.getenv('AI_API_KEY')
        or os.getenv('GEMINI_API_KEY')
        or os.getenv('OPENAI_API_KEY')
        or ''
    ).strip()
    AI_BASE_URL = os.getenv('AI_BASE_URL', '').strip()
    AI_TIMEOUT_SECONDS = float(os.getenv('AI_TIMEOUT_SECONDS', '15'))
    AI_TEMPERATURE = float(os.getenv('AI_TEMPERATURE', '0.0'))
    AI_MAX_RETRIES = int(os.getenv('AI_MAX_RETRIES', '1'))
    ASSISTANT_RATE_LIMIT_PER_MINUTE = int(
        os.getenv('ASSISTANT_RATE_LIMIT_PER_MINUTE', '30')
    )

    # Phase 8: Configurable Email Provider & Notification Dispatcher (never hardcode secrets)
    MAIL_PROVIDER = os.getenv('MAIL_PROVIDER', 'disabled').strip().lower()
    MAIL_HOST = os.getenv('MAIL_HOST', '').strip()
    MAIL_PORT = int(os.getenv('MAIL_PORT', '587'))
    MAIL_USERNAME = os.getenv('MAIL_USERNAME', '').strip()
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD', '')
    MAIL_FROM_ADDRESS = os.getenv('MAIL_FROM_ADDRESS', 'noreply@eventflow.local').strip()
    MAIL_FROM_NAME = os.getenv('MAIL_FROM_NAME', 'EventFlow Organizing Team').strip()
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
    MAIL_USE_SSL = os.getenv('MAIL_USE_SSL', 'false').lower() == 'true'
    MAIL_TIMEOUT_SECONDS = float(os.getenv('MAIL_TIMEOUT_SECONDS', '10'))
    MAIL_MAX_RETRIES = int(os.getenv('MAIL_MAX_RETRIES', '3'))
    MAIL_ASYNC_DISPATCH = os.getenv('MAIL_ASYNC_DISPATCH', 'true').lower() == 'true'
    ADMIN_APP_BASE_URL = os.getenv('ADMIN_APP_BASE_URL', 'http://127.0.0.1:5173').strip().rstrip('/')
    MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE = int(
        os.getenv('MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE', '15')
    )

    def db_params(self) -> dict:
        return {
            'host': self.MYSQL_HOST,
            'port': self.MYSQL_PORT,
            'user': self.MYSQL_USER,
            'password': self.MYSQL_PASSWORD,
            'database': self.MYSQL_DATABASE,
        }

    def ai_params(self) -> dict:
        return {
            'provider': self.AI_PROVIDER,
            'model': self.AI_MODEL_NAME,
            'api_key': self.AI_API_KEY,
            'base_url': self.AI_BASE_URL,
            'timeout_seconds': self.AI_TIMEOUT_SECONDS,
            'temperature': self.AI_TEMPERATURE,
            'max_retries': self.AI_MAX_RETRIES,
        }

    def mail_params(self) -> dict:
        return {
            'provider': self.MAIL_PROVIDER,
            'host': self.MAIL_HOST,
            'port': self.MAIL_PORT,
            'username': self.MAIL_USERNAME,
            'password': self.MAIL_PASSWORD,
            'from_address': self.MAIL_FROM_ADDRESS,
            'from_name': self.MAIL_FROM_NAME,
            'use_tls': self.MAIL_USE_TLS,
            'use_ssl': self.MAIL_USE_SSL,
            'timeout_seconds': self.MAIL_TIMEOUT_SECONDS,
            'max_retries': self.MAIL_MAX_RETRIES,
            'async_dispatch': self.MAIL_ASYNC_DISPATCH,
            'admin_base_url': self.ADMIN_APP_BASE_URL,
        }


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""


class TestingConfig(BaseConfig):
    """Isolated test configuration pointing to MYSQL_TEST_DATABASE."""

    TESTING = True
    MYSQL_DATABASE = os.getenv('MYSQL_TEST_DATABASE', 'event_registration_test_db')
    ASSISTANT_RATE_LIMIT_PER_MINUTE = 1000
    MANUAL_NOTIFICATION_RETRY_LIMIT_PER_MINUTE = 1000
    MAIL_ASYNC_DISPATCH = False
    MAIL_PROVIDER = 'disabled'
    AI_API_KEY = ''


def get_config(env_name: str | None = None) -> BaseConfig:
    target = (env_name or os.getenv('FLASK_ENV', 'development')).lower()
    if target == 'testing':
        return TestingConfig()
    return DevelopmentConfig()
