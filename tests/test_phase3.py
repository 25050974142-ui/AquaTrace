import re
from io import BytesIO

import pytest

from app import create_app, db
from app.models import (
    IotDevice,
    NotificationLog,
    Region,
    RiverEdge,
    Sample,
    SensorReading,
    User,
    WaterSource,
)
from app.services.diagnosis import save_result
from app.services.telemetri import process_reading
from seed import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "phase3-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'phase3.db'}",
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        }
    )
    with application.app_context():
        db.create_all()
        seed_database()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _login(client, email):
    page = client.get("/login")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)
    ).group(1)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": "AquaTraceDemo123!",
        },
    )


def test_source_report_accepts_safe_photo_and_rejects_unsupported_extension(app):
    client = app.test_client()
    assert _login(client, "warga@aquatrace.test").status_code == 302
    with app.app_context():
        region_id = Region.query.order_by(Region.id).first().id
        initial_source_count = WaterSource.query.count()

    form = client.get("/warga/sumber/baru").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', form).group(1)
    png = (
        b"\x89PNG\r\n\x1a\n"
        b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    )
    uploaded = client.post(
        "/warga/sumber/baru",
        data={
            "csrf_token": token,
            "nama": "Sumber Foto Uji",
            "tipe": "sumur",
            "region_id": str(region_id),
            "lat": "-7.25",
            "lng": "112.75",
            "foto": (BytesIO(png), "kondisi.PNG", "image/png"),
        },
    )
    assert uploaded.status_code == 302
    with app.app_context():
        source = WaterSource.query.filter_by(nama="Sumber Foto Uji").one()
        assert source.foto_path.startswith("uploads/")
        stored_file = app.config["UPLOAD_FOLDER"] + "\\" + source.foto_path.rsplit("/", 1)[1]
        with open(stored_file, "rb") as image_file:
            assert image_file.read() == png
        assert WaterSource.query.count() == initial_source_count + 1

    invalid = client.post(
        "/warga/sumber/baru",
        data={
            "csrf_token": token,
            "nama": "Sumber File Ditolak",
            "tipe": "sumur",
            "region_id": str(region_id),
            "lat": "-7.25",
            "lng": "112.75",
            "foto": (BytesIO(b"<svg></svg>"), "malware.svg", "image/svg+xml"),
        },
    )
    assert invalid.status_code == 302
    assert "JPG, JPEG, PNG, atau WebP" in client.get(
        "/warga/sumber/baru"
    ).get_data(as_text=True)
    spoofed = client.post(
        "/warga/sumber/baru",
        data={
            "csrf_token": token,
            "nama": "Sumber Gambar Palsu",
            "tipe": "sumur",
            "region_id": str(region_id),
            "lat": "-7.25",
            "lng": "112.75",
            "foto": (BytesIO(b"<svg></svg>"), "gambar.jpg", "image/jpeg"),
        },
    )
    assert spoofed.status_code == 302
    assert "Isi file tidak sesuai" in client.get(
        "/warga/sumber/baru"
    ).get_data(as_text=True)
    with app.app_context():
        assert WaterSource.query.filter_by(nama="Sumber File Ditolak").first() is None
        assert WaterSource.query.filter_by(nama="Sumber Gambar Palsu").first() is None


def test_lab_result_creates_resident_in_app_and_dry_run_delivery_logs(app):
    with app.app_context():
        resident = User.query.filter_by(role="warga").first()
        tester = User.query.filter_by(role="petugas_lab").first()
        region = Region.query.first()
        source = WaterSource(
            nama="Sumber Uji Notifikasi Lab",
            tipe="sumur",
            region_id=region.id,
            dibuat_oleh=resident.id,
        )
        db.session.add(source)
        db.session.flush()
        sample = Sample(
            source_id=source.id,
            diajukan_oleh=resident.id,
            status="diproses",
        )
        db.session.add(sample)
        db.session.commit()
        sample_id = sample.id
        resident_id = resident.id

        result = save_result(
            sample_id,
            tester.id,
            {"ph": 7.0, "kekeruhan_ntu": 1.0, "tds_mgl": 100.0},
        )
        assert result.vonis == "BERSIH"
        entries = NotificationLog.query.filter_by(
            event_type="lab_result"
        ).all()
        assert any(
            entry.user_id == resident_id
            and entry.channel == "in_app"
            and entry.status == "in_app"
            and not entry.is_read
            for entry in entries
        )
        assert {entry.channel: entry.status for entry in entries if entry.channel != "in_app"} == {
            "email": "dry_run",
            "webhook": "dry_run",
        }


def test_iot_unsafe_reading_notifies_admin_and_lab(app):
    with app.app_context():
        region = Region.query.first()
        upstream = WaterSource(
            nama="Sumber Hulu IoT Uji",
            tipe="sungai",
            region_id=region.id,
        )
        downstream = WaterSource(
            nama="Sumber Hilir IoT Uji",
            tipe="sungai",
            region_id=region.id,
        )
        db.session.add_all([upstream, downstream])
        db.session.flush()
        db.session.add(
            RiverEdge(
                dari_source_id=upstream.id,
                ke_source_id=downstream.id,
                jarak_km=1.5,
                sumber_jarak="simulasi",
                terverifikasi=False,
            )
        )
        device = IotDevice(
            source_id=upstream.id,
            kode="PHASE3-ALERT-SENSOR",
            nama="Sensor Uji Peringatan",
            api_key_hash="0" * 64,
            aktif=True,
        )
        db.session.add(device)
        db.session.flush()
        reading = SensorReading(
            device_id=device.id,
            source_id=device.source_id,
            ph=5.0,
            kekeruhan_ntu=1.0,
            tds_mgl=100.0,
            status="antri",
        )
        db.session.add(reading)
        db.session.commit()

        outcome = process_reading(reading.id)
        assert outcome["vonis"] == "TIDAK_LAYAK"
        notifications = NotificationLog.query.filter_by(
            event_type="iot_anomaly", channel="in_app"
        ).all()
        assert {entry.user.role for entry in notifications} == {"admin", "petugas_lab"}
        assert all(not entry.is_read for entry in notifications)
        upstream_alerts = NotificationLog.query.filter_by(
            event_type="upstream_pollution", channel="in_app"
        ).all()
        assert {entry.user.role for entry in upstream_alerts} == {
            "admin",
            "petugas_lab",
        }

    client = app.test_client()
    assert _login(client, "admin@aquatrace.test").status_code == 302
    log_page = client.get("/admin/notifikasi")
    assert log_page.status_code == 200
    assert "iot_anomaly" in log_page.get_data(as_text=True)


def test_notification_can_be_marked_read_only_by_its_recipient(app):
    with app.app_context():
        resident = User.query.filter_by(role="warga").first()
        entry = NotificationLog(
            user_id=resident.id,
            channel="in_app",
            event_type="lab_result",
            title="Hasil uji tersedia",
            message="Buka detail sampel untuk melihat hasil.",
            status="in_app",
        )
        db.session.add(entry)
        db.session.commit()
        entry_id = entry.id

    client = app.test_client()
    assert _login(client, "warga@aquatrace.test").status_code == 302
    dashboard = client.get("/warga/dashboard").get_data(as_text=True)
    assert "notification-preview" in dashboard
    assert "notification-count" in dashboard
    listing = client.get("/notifikasi").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', listing).group(1)
    response = client.post(
        f"/notifikasi/{entry_id}/baca",
        data={"csrf_token": token},
    )
    assert response.status_code == 302
    with app.app_context():
        entry = db.session.get(NotificationLog, entry_id)
        assert entry.is_read is True
