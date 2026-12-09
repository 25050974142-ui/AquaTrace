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
    return jsonify(
        remote_addr=request.remote_addr,
        scheme=request.scheme,
        host=request.host,
        script_root=request.script_root,
    )

with app.test_client() as client:
    response = client.get(
        "/__proxy_check",
        headers={
            "X-Forwarded-For": "203.0.113.8",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "aquatrace.example.test",
            "X-Forwarded-Prefix": "/aquatrace",
        },
    )
    print(json.dumps({
        "app_env": app.config["APP_ENV"],
        "debug": app.config["DEBUG"],
        "secure": app.config["SESSION_COOKIE_SECURE"],
        "httponly": app.config["SESSION_COOKIE_HTTPONLY"],
        "samesite": app.config["SESSION_COOKIE_SAMESITE"],
        "csrf_time_limit": app.config["WTF_CSRF_TIME_LIMIT"],
        "proxy_fix": isinstance(app.wsgi_app, ProxyFix),
        "remote_addr": response.json["remote_addr"],
        "scheme": response.json["scheme"],
        "host": response.json["host"],
        "script_root": response.json["script_root"],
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
        "csrf_time_limit": None,
        "proxy_fix": True,
        "remote_addr": "203.0.113.8",
        "scheme": "https",
        "host": "aquatrace.example.test",
        "script_root": "/aquatrace",
    }


def test_secret_key_fallback_is_persisted_between_loads(tmp_path):
    from config import _load_or_create_secret_key

    first_key = _load_or_create_secret_key(tmp_path)
    second_key = _load_or_create_secret_key(tmp_path)

    assert first_key == second_key
    assert len(first_key) >= 48
    assert (tmp_path / ".secret_key").read_text(encoding="ascii").strip() == first_key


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


def test_backup_script_imports_project_when_run_outside_repository(tmp_path):
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.update(
        {
            "APP_ENV": "development",
            "SECRET_KEY": "test-backup-script-secret",
            "DATABASE_URL": f"sqlite:///{tmp_path / 'not-created.db'}",
        }
    )
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "backup_sqlite.py")],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        check=True,
        text=True,
    )

    assert "File database SQLite belum ada; backup dilewati." in result.stdout


def test_alwaysdata_deploy_uses_project_venv_and_pythonpath():
    workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(
        encoding="utf-8"
    )

    assert "cd /home/aquatracer/AquaTrace" in workflow
    assert "export PYTHONPATH=." in workflow
    assert (
        "/home/aquatracer/AquaTrace/venv/bin/python scripts/backup_sqlite.py"
        in workflow
    )
    assert (
        "/home/aquatracer/AquaTrace/venv/bin/flask --app wsgi:app db upgrade"
        in workflow
    )
    assert (
        "/home/aquatracer/AquaTrace/venv/bin/flask --app wsgi:app sync-thresholds"
        in workflow
    )
