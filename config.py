import os

from dotenv import load_dotenv

load_dotenv()

APP_ENV = (os.getenv("APP_ENV") or os.getenv("FLASK_ENV") or "development").strip().lower()
IS_PRODUCTION = APP_ENV in {"prod", "production"}
SECRET_KEY = os.getenv("SECRET_KEY")
DATABASE_URL = os.getenv("DATABASE_URL")

if IS_PRODUCTION and not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be configured when APP_ENV is production.")
if IS_PRODUCTION and not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be configured when APP_ENV is production.")

DATABASE_URL = DATABASE_URL or "sqlite:///aquatrace.db"
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
elif DATABASE_URL.startswith("mysql://"):
    DATABASE_URL = DATABASE_URL.replace("mysql://", "mysql+pymysql://", 1)


def _env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    APP_ENV = APP_ENV
    SECRET_KEY = SECRET_KEY or "development-only-change-me"
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_PRODUCTION or _env_bool("SESSION_COOKIE_SECURE")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    SOURCE_PHOTO_MAX_BYTES = 5 * 1024 * 1024
    UPLOAD_FOLDER = os.getenv(
        "AQUATRACE_UPLOAD_FOLDER",
        os.path.join(os.path.dirname(__file__), "app", "static", "uploads"),
    )
    NOTIFICATION_SMTP_HOST = os.getenv("NOTIFICATION_SMTP_HOST")
    NOTIFICATION_SMTP_PORT = int(os.getenv("NOTIFICATION_SMTP_PORT", "587"))
    NOTIFICATION_SMTP_USERNAME = os.getenv("NOTIFICATION_SMTP_USERNAME")
    NOTIFICATION_SMTP_PASSWORD = os.getenv("NOTIFICATION_SMTP_PASSWORD")
    NOTIFICATION_SMTP_FROM = os.getenv("NOTIFICATION_SMTP_FROM")
    NOTIFICATION_SMTP_USE_TLS = os.getenv(
        "NOTIFICATION_SMTP_USE_TLS", "true"
    ).lower() == "true"
    NOTIFICATION_WEBHOOK_URL = os.getenv("NOTIFICATION_WEBHOOK_URL")
    NOTIFICATION_TELEGRAM_BOT_TOKEN = os.getenv(
        "NOTIFICATION_TELEGRAM_BOT_TOKEN"
    )
    NOTIFICATION_TELEGRAM_CHAT_ID = os.getenv("NOTIFICATION_TELEGRAM_CHAT_ID")
    NOTIFICATION_WEBHOOK_TIMEOUT = float(
        os.getenv("NOTIFICATION_WEBHOOK_TIMEOUT", "3")
    )
    NOTIFICATIONS_ALLOW_EXTERNAL_IN_TESTS = False
    IOT_AUTO_PROSES = os.getenv("IOT_AUTO_PROSES", "true").lower() == "true"
    IOT_INGEST_RATE_LIMIT = int(os.getenv("IOT_INGEST_RATE_LIMIT", "60"))
    IOT_INGEST_RATE_WINDOW_SECONDS = float(
        os.getenv("IOT_INGEST_RATE_WINDOW_SECONDS", "60")
    )
    DEBUG = not IS_PRODUCTION and _env_bool("FLASK_DEBUG")
    PROXY_FIX_ENABLED = _env_bool("PROXY_FIX_ENABLED", IS_PRODUCTION)
    PROXY_FIX_X_FOR = int(os.getenv("PROXY_FIX_X_FOR", "1" if IS_PRODUCTION else "0"))
    PROXY_FIX_X_PROTO = int(os.getenv("PROXY_FIX_X_PROTO", "1" if IS_PRODUCTION else "0"))
    PROXY_FIX_X_HOST = int(os.getenv("PROXY_FIX_X_HOST", "1" if IS_PRODUCTION else "0"))
    PROXY_FIX_X_PORT = int(os.getenv("PROXY_FIX_X_PORT", "1" if IS_PRODUCTION else "0"))
