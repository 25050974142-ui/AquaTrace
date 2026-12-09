import os
from urllib.parse import urlsplit

from flask import Flask, flash, redirect, request, session, url_for
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.middleware.proxy_fix import ProxyFix

db = SQLAlchemy()
csrf = CSRFProtect()


@event.listens_for(Engine, "connect")
def _configure_sqlite_connection(connection, _):
    if connection.__class__.__module__.startswith("sqlite3"):
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object("config.Config")
    if test_config:
        app.config.update(test_config)
    app.wsgi_app = ProxyFix(
        app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1
    )
    os.makedirs(app.instance_path, exist_ok=True)
    db.init_app(app)
    Migrate(app, db, compare_type=True, render_as_batch=True)
    csrf.init_app(app)

    @app.cli.command("sync-thresholds")
    def sync_thresholds_command():
        """Synchronize persisted diagnosis settings with thresholds.py."""
        from app.services.diagnosis import (
            get_active_thresholds,
            synchronize_master_parameters,
            synchronize_threshold_config,
        )

        with db.session.begin():
            config, created = synchronize_threshold_config()
            synchronize_master_parameters(get_active_thresholds())
            config_id = config.id
        action = "dibuat" if created else "sudah sesuai"
        print(f"Ambang diagnosis {action} (versi #{config_id}).")

    with app.app_context():
        from app import models  # noqa: F401
        from app.routes.auth import auth_bp
        from app.routes.admin import admin_bp
        from app.routes.api import api_bp
        from app.routes.notifications import notifications_bp
        from app.routes.pages import pages_bp
        from app.routes.reports import reports_bp
        from app.routes.warga import warga_bp
        from app.routes.petugas import petugas_bp

        app.register_blueprint(auth_bp)
        app.register_blueprint(admin_bp)
        app.register_blueprint(api_bp)
        app.register_blueprint(notifications_bp)
        app.register_blueprint(pages_bp)
        app.register_blueprint(reports_bp)
        app.register_blueprint(warga_bp)
        app.register_blueprint(petugas_bp)

    @app.before_request
    def load_logged_in_user():
        from flask import g, session

        from app.models import User

        user_id = session.get("user_id")
        g.user = db.session.get(User, user_id) if user_id else None
        if g.user is not None and not g.user.aktif:
            session.clear()
            g.user = None

    @app.after_request
    def set_content_security_policy(response):
        response.headers["Content-Security-Policy"] = app.config[
            "CONTENT_SECURITY_POLICY"
        ]
        return response

    @app.context_processor
    def inject_user():
        from flask import g

        user = getattr(g, "user", None)
        if user is None:
            return {"current_user": None}

        from app.models import NotificationLog

        query = NotificationLog.query.filter_by(
            user_id=user.id, channel="in_app", is_read=False
        )
        return {
            "current_user": user,
            "notification_unread_count": query.count(),
            "recent_notifications": query.order_by(
                NotificationLog.created_at.desc(), NotificationLog.id.desc()
            )
            .limit(3)
            .all(),
        }

    @app.errorhandler(403)
    def forbidden(_error):
        from flask import render_template

        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        from flask import render_template

        return render_template("errors/404.html"), 404

    @app.errorhandler(CSRFError)
    def handle_csrf_error(_error):
        if request.endpoint == "auth.logout" or request.path == "/logout":
            session.clear()
            flash("Sesi Anda telah berakhir.", "info")
            return redirect(url_for("pages.landing"))

        flash("Sesi formulir kedaluwarsa, silakan coba lagi.", "error")
        destination = url_for("pages.landing")
        referrer = request.referrer
        if referrer:
            parsed_referrer = urlsplit(referrer)
            if (
                parsed_referrer.scheme == request.scheme
                and parsed_referrer.netloc.lower() == request.host.lower()
            ) or (
                not parsed_referrer.scheme
                and not parsed_referrer.netloc
                and parsed_referrer.path.startswith("/")
                and not parsed_referrer.path.startswith("//")
            ):
                destination = referrer
        return redirect(destination)

    return app
