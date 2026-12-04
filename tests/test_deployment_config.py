import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_wsgi_exports_flask_application():
    environment = os.environ.copy()
    environment.update(
        {
            "APP_ENV": "development",
            "SECRET_KEY": "test-wsgi-secret-key",
            "DATABASE_URL": "sqlite://",
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from flask import Flask; from wsgi import app; print(isinstance(app, Flask))",
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        check=True,
        text=True,
    )

    assert result.stdout.strip() == "True"


def test_production_environment_enables_secure_cookies_and_proxy_fix():
    environment = os.environ.copy()
    environment.update(
        {
            "APP_ENV": "production",
            "FLASK_ENV": "development",
            "FLASK_DEBUG": "true",
            "SECRET_KEY": "test-production-secret-key",
            "DATABASE_URL": "sqlite://",
            "SESSION_COOKIE_SECURE": "false",
        }
    )
    script = """
import json
from flask import jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix
from app import create_app

app = create_app()
@app.get("/__proxy_check")
def proxy_check():
    return jsonify(remote_addr=request.remote_addr, scheme=request.scheme)

with app.test_client() as client:
    response = client.get(
        "/__proxy_check",
        headers={"X-Forwarded-For": "203.0.113.8", "X-Forwarded-Proto": "https"},
    )
    print(json.dumps({
        "app_env": app.config["APP_ENV"],
        "debug": app.config["DEBUG"],
        "secure": app.config["SESSION_COOKIE_SECURE"],
        "httponly": app.config["SESSION_COOKIE_HTTPONLY"],
        "samesite": app.config["SESSION_COOKIE_SAMESITE"],
        "proxy_fix": isinstance(app.wsgi_app, ProxyFix),
        "remote_addr": response.json["remote_addr"],
        "scheme": response.json["scheme"],
    }))
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        check=True,
        text=True,
    )
    config = json.loads(result.stdout.strip().splitlines()[-1])

    assert config == {
        "app_env": "production",
        "debug": False,
        "secure": True,
        "httponly": True,
        "samesite": "Lax",
        "proxy_fix": True,
        "remote_addr": "203.0.113.8",
        "scheme": "https",
    }


def test_postgresql_urls_use_the_installed_psycopg2_driver():
    environment = os.environ.copy()
    environment.update(
        {
            "APP_ENV": "development",
            "SECRET_KEY": "test-postgresql-driver-secret",
            "DATABASE_URL": "postgresql://localhost/aquatrace",
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from config import DATABASE_URL; print(DATABASE_URL)",
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        check=True,
        text=True,
    )

    assert result.stdout.strip() == "postgresql+psycopg2://localhost/aquatrace"
