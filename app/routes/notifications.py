from flask import Blueprint, abort, flash, g, redirect, render_template, url_for

from app import db
from app.models import NotificationLog
from app.routes.auth import role_required

notifications_bp = Blueprint("notifications", __name__)
ALL_ROLES = ("warga", "petugas_lab", "admin")


@notifications_bp.get("/notifikasi")
@role_required(*ALL_ROLES)
def index():
    entries = (
        NotificationLog.query.filter_by(user_id=g.user.id, channel="in_app")
        .order_by(NotificationLog.created_at.desc(), NotificationLog.id.desc())
        .limit(100)
        .all()
    )
    return render_template("notifications/index.html", entries=entries)


@notifications_bp.post("/notifikasi/<int:notification_id>/baca")
@role_required(*ALL_ROLES)
def mark_read(notification_id):
    entry = NotificationLog.query.filter_by(
        id=notification_id,
        user_id=g.user.id,
        channel="in_app",
    ).first()
    if entry is None:
        abort(404)
    if not entry.is_read:
        entry.is_read = True
        db.session.commit()
        flash("Notifikasi ditandai sudah dibaca.", "success")
    return redirect(url_for("notifications.index"))


@notifications_bp.get("/admin/notifikasi")
@role_required("admin")
def admin_log():
    entries = NotificationLog.query.order_by(
        NotificationLog.created_at.desc(), NotificationLog.id.desc()
    ).limit(500).all()
    return render_template("admin/notifikasi.html", entries=entries)
