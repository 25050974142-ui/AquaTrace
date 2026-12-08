import json
import logging
import smtplib
import urllib.request
from email.message import EmailMessage

from flask import current_app

from app import db
from app.models import NotificationLog, User, WaterSource

logger = logging.getLogger(__name__)


def _record(user_id, channel, event_type, title, message, status):
    log_entry = NotificationLog(
        user_id=user_id,
        channel=channel,
        event_type=event_type,
        title=title,
        message=message,
        status=status,
    )
    db.session.add(log_entry)
    return log_entry


def _external_delivery_enabled():
    return not current_app.testing or current_app.config.get(
        "NOTIFICATIONS_ALLOW_EXTERNAL_IN_TESTS", False
    )


def _send_email(user, title, message):
    host = current_app.config.get("NOTIFICATION_SMTP_HOST")
    sender = current_app.config.get("NOTIFICATION_SMTP_FROM")
    username = current_app.config.get("NOTIFICATION_SMTP_USERNAME")
    password = current_app.config.get("NOTIFICATION_SMTP_PASSWORD")
    if (
        not host
        or not sender
        or not username
        or not password
        or not _external_delivery_enabled()
    ):
        return "dry_run"

    email = EmailMessage()
    email["Subject"] = title
    email["From"] = sender
    email["To"] = user.email
    email.set_content(message)
    try:
        with smtplib.SMTP(
            host,
            current_app.config["NOTIFICATION_SMTP_PORT"],
            timeout=current_app.config["NOTIFICATION_WEBHOOK_TIMEOUT"],
        ) as smtp:
            if current_app.config["NOTIFICATION_SMTP_USE_TLS"]:
                smtp.starttls()
            smtp.login(username, password)
            smtp.send_message(email)
    except Exception:
        logger.exception("Pengiriman notifikasi email gagal untuk user_id=%s", user.id)
        return "failed"
    return "sent"


def _send_webhook(title, message):
    webhook_url = current_app.config.get("NOTIFICATION_WEBHOOK_URL")
    telegram_token = current_app.config.get("NOTIFICATION_TELEGRAM_BOT_TOKEN")
    telegram_chat_id = current_app.config.get("NOTIFICATION_TELEGRAM_CHAT_ID")
    is_telegram = bool(telegram_token and telegram_chat_id)
    if not (webhook_url or is_telegram) or not _external_delivery_enabled():
        return "dry_run"

    if is_telegram:
        webhook_url = f"https://api.telegram.org/bot{telegram_token}/sendMessage"
        body = {"chat_id": telegram_chat_id, "text": f"{title}\n{message}"}
    else:
        body = {"title": title, "message": message}
    payload = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            request, timeout=current_app.config["NOTIFICATION_WEBHOOK_TIMEOUT"]
        ) as response:
            if not 200 <= response.status < 300:
                raise OSError(f"Webhook merespons HTTP {response.status}.")
    except Exception:
        logger.exception("Pengiriman notifikasi webhook gagal")
        return "failed"
    return "sent"


def notify_users(user_ids, event_type, title, message):
    ids = list(dict.fromkeys(user_id for user_id in user_ids if user_id is not None))
    if not ids:
        return []

    users = User.query.filter(User.id.in_(ids)).all()
    in_app_logs = [
        _record(user.id, "in_app", event_type, title, message, "in_app")
        for user in users
    ]
    db.session.commit()

    for user in users:
        _record(
            user.id,
            "email",
            event_type,
            title,
            message,
            _send_email(user, title, message),
        )
    _record(
        None,
        "webhook",
        event_type,
        title,
        message,
        _send_webhook(title, message),
    )
    db.session.commit()
    return in_app_logs


def notify_roles(roles, event_type, title, message):
    user_ids = [
        user_id
        for (user_id,) in db.session.query(User.id)
        .filter(User.role.in_(tuple(roles)), User.aktif.is_(True))
        .all()
    ]
    return notify_users(user_ids, event_type, title, message)


def notify_source_quality_alert(source_id, status, event_type):
    source = db.session.get(WaterSource, source_id)
    if source is None or status not in {"WASPADA", "TIDAK_LAYAK"}:
        return

    notify_roles(
        ("admin", "petugas_lab"),
        event_type,
        "Peringatan kualitas sumber air",
        f"{source.nama} berstatus {status}. Periksa hasil pengukuran dan tindak lanjut.",
    )

    from app.services.jaringan import trace_downstream

    for impact in trace_downstream(source_id):
        downstream = impact["source"]
        notify_roles(
            ("admin", "petugas_lab"),
            "upstream_pollution",
            "Peringatan potensi dampak hulu-hilir",
            (
                f"{source.nama} ({status}) berpotensi berdampak pada "
                f"{downstream.nama}, sekitar {impact['distance_km']:.2f} km "
                "di hilir. Ini indikasi jaringan, bukan konfirmasi pencemaran."
            ),
        )


def notify_lab_result(sample, result, previous_source_status):
    notify_roles(
        ("admin", "petugas_lab"),
        "lab_result_review",
        f"Hasil sementara sampel #{sample.id} menunggu telaah",
        (
            f"Hasil screening {sample.source.nama} tersimpan. "
            "Hasil belum final sampai telaah internal selesai dan bukan "
            "sertifikasi kualitas air."
        ),
    )

    if sample.diajukan_oleh is not None:
        notify_users(
            [sample.diajukan_oleh],
            "lab_result",
            f"Hasil sementara sampel #{sample.id} tersedia",
            (
                f"Hasil screening {sample.source.nama}: "
                f"{result.vonis or 'belum diklasifikasikan'}. "
                "Hasil ini belum final sampai telaah internal selesai."
            ),
        )

    if (
        result.vonis in {"WASPADA", "TIDAK_LAYAK"}
        and previous_source_status != result.vonis
    ):
        notify_source_quality_alert(
            sample.source_id, result.vonis, "lab_anomaly"
        )


def notify_lab_sample_waiting(sample):
    notify_roles(
        ("admin", "petugas_lab"),
        "sample_waiting",
        f"Sampel #{sample.id} menunggu pemeriksaan",
        f"Sampel dari {sample.source.nama} baru masuk ke antrean Petugas Lab.",
    )
