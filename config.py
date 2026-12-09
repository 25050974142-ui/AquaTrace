import os
import secrets
import time

from dotenv import load_dotenv

load_dotenv()

APP_ENV = (os.getenv("APP_ENV") or os.getenv("FLASK_ENV") or "development").strip().lower()
IS_PRODUCTION = APP_ENV in {"prod", "production"}
DATABASE_URL = os.getenv("DATABASE_URL")


def _load_or_create_secret_key(instance_path=None):
    if instance_path is None:
        instance_path = os.path.join(os.path.dirname(__file__), "instance")

    os.makedirs(instance_path, exist_ok=True)
    secret_path = os.path.join(instance_path, ".secret_key")
    try:
        descriptor = os.open(
            secret_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
        )
    except FileExistsError:
        for _ in range(100):
            try:
                with open(secret_path, encoding="ascii") as secret_file:
                    secret_key = secret_file.read().strip()
            except FileNotFoundError:
                secret_key = ""
            if secret_key:
                return secret_key
            time.sleep(0.01)
        raise RuntimeError("The persistent SECRET_KEY file is empty or unreadable.")

    secret_key = secrets.token_urlsafe(48)
    with os.fdopen(descriptor, "w", encoding="ascii") as secret_file:
        secret_file.write(secret_key + "\n")
        secret_file.flush()
        os.fsync(secret_file.fileno())
    return secret_key


SECRET_KEY = os.getenv("SECRET_KEY") or _load_or_create_secret_key()
if IS_PRODUCTION and not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be configured when APP_ENV is production.")

DATABASE_URL = DATABASE_URL or "sqlite:///aquatrace.db"
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg2://", 1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg2://", 1
    )
elif DATABASE_URL.startswith("mysql://"):
    DATABASE_URL = DATABASE_URL.replace("mysql://", "mysql+pymysql://", 1)


def _env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    APP_ENV = APP_ENV
    SECRET_KEY = SECRET_KEY
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob: https://tile.openstreetmap.org; "
        "font-src 'self'; "
        "connect-src 'self' https://tile.openstreetmap.org; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'self'"
    )
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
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
    DEBUG = not IS_PRODUCTION and _env_bool("FLASK_DEBUG")
