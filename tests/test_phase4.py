from datetime import datetime
from io import BytesIO
import re

from openpyxl import load_workbook
import pytest

from app import create_app, db
from app.models import DiagnosisThresholdConfig, Region, Sample, TestResult, User, WaterSource
from app.services.diagnosis import get_active_thresholds
from app.services.ika import calculate_ika
from tests.factories import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "phase-four-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'phase-four.db'}",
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
    page = client.get("/login").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": "test-only-password",
        },
    )


def _csrf(client, path):
    page = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)


def test_admin_can_save_adjusted_threshold_preset_as_a_version(app):
    client = app.test_client()
    assert _login(client, "admin@example.test").status_code == 302
    page = client.get("/admin/diagnosis").get_data(as_text=True)
    assert 'data-threshold-preset' in page
    assert 'value="air_minum_permenkes"' in page
    assert "Lampiran VI menetapkan TSS, bukan kekeruhan" in page
    assert "nilai contoh/belum diverifikasi" in page

    response = client.post(
        "/admin/diagnosis",
        data={
            "csrf_token": _csrf(client, "/admin/diagnosis"),
            "preset": "air_minum_permenkes",
            "ph_min": "6.5",
            "ph_max": "8.3",
            "kekeruhan_max_ntu": "2.5",
            "tds_max_mgl": "250",
            "sisa_klorin_min_mgl": "0.2",
            "sisa_klorin_max_mgl": "0.5",
            "catatan": "Disesuaikan untuk unit uji.",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "versi baru" in response.get_data(as_text=True)
    with app.app_context():
        config = DiagnosisThresholdConfig.query.one()
        assert config.ph_max == 8.3
        assert config.kekeruhan_max_ntu == 2.5
        assert "Preset: air_minum_permenkes" in config.catatan
        assert "Disesuaikan untuk unit uji." in config.catatan
        assert get_active_thresholds()["IS_EXAMPLE"] is True


def test_ika_formula_and_trends_api_filter_descendant_regions(app):
    ideal = calculate_ika(7.5, 0, 0)
    assert ideal["score"] == 100
    assert ideal["category"] == "Sangat Baik"
    assert calculate_ika(7.5, 5000, 1000)["category"] == "Buruk"
    with pytest.raises(ValueError):
        calculate_ika(15, 0, 0)

    with app.app_context():
        province = Region.query.filter_by(level="provinsi").first()
        child = Region(nama="Kabupaten IKA Uji", level="kabupaten", parent=province)
        grandchild = Region(
            nama="Kecamatan IKA Uji", level="kecamatan", parent=child
        )
        source = WaterSource(
            nama="Sumber IKA Uji",
            tipe="sungai",
            region=grandchild,
            status_terakhir="BERSIH",
        )
        db.session.add_all([child, grandchild, source])
        db.session.flush()
        source_id = source.id
        parent_id = child.id
        for day, values in (
            (5, (7.5, 0, 0)),
            (12, (7.5, 5000, 1000)),
        ):
            db.session.add(
                TestResult(
                    source_id=source_id,
                    ph=values[0],
                    tds_mgl=values[1],
                    kekeruhan_ntu=values[2],
                    vonis="BERSIH",
                    jejak_keputusan="Uji IKA",
                    sumber_data="simulasi",
                    review_status="tervalidasi_internal",
                    created_at=datetime(2099, 1, day, 12),
                )
            )
        db.session.commit()

    response = app.test_client().get(
        f"/api/analytics/trends?period=monthly&start_date=2099-01-01"
        f"&end_date=2099-01-31&region_id={parent_id}"
    )
    assert response.status_code == 200
    data = response.json["data"]
    assert data["result_count"] == 2
    assert data["average_score"] == 70
    assert data["category"] == "Sedang"
    assert data["trend"] == [
        {"period_start": "2099-01-01", "average_score": 70, "result_count": 2}
    ]
    assert data["regions"][0]["region_name"] == "Kecamatan IKA Uji"
    assert data["regions"][0]["result_count"] == 2
    assert response.json["last_operation"].startswith("IKA monthly")
    assert app.test_client().get("/api/analytics/trends?period=yearly").status_code == 422


def test_pdf_and_filtered_csv_xlsx_exports_return_nonempty_documents(app):
    with app.app_context():
        admin = User.query.filter_by(email="admin@example.test").one()
        warga = User.query.filter_by(email="warga@example.test").one()
        source = WaterSource.query.filter_by(dibuat_oleh=warga.id).first()
        if source is None:
            source = WaterSource.query.order_by(WaterSource.id).first()
        sample = Sample(
            source_id=source.id,
            diajukan_oleh=warga.id,
            asal="warga",
            status="selesai",
        )
        db.session.add(sample)
        db.session.flush()
        result = TestResult(
            sample_id=sample.id,
            source_id=source.id,
            ph=7.2,
            tds_mgl=180,
            kekeruhan_ntu=2,
            vonis="BERSIH",
            jejak_keputusan="pH, TDS, dan kekeruhan berada dalam ambang screening.",
            diuji_oleh=admin.id,
        )
        db.session.add(result)
        db.session.commit()
        sample_id = sample.id
        result_id = result.id
        source_name = source.nama

    citizen = app.test_client()
    assert _login(citizen, "warga@example.test").status_code == 302
    detail = citizen.get(f"/warga/sampel/{sample_id}")
    assert detail.status_code == 200
    assert b"Unduh laporan PDF" in detail.data
    pdf = citizen.get(f"/reports/results/{result_id}.pdf")
    assert pdf.status_code == 200
    assert pdf.mimetype == "application/pdf"
    assert pdf.data.startswith(b"%PDF") and len(pdf.data) > 500

    admin_client = app.test_client()
    assert _login(admin_client, "admin@example.test").status_code == 302
    admin_pdf = admin_client.get(f"/reports/results/{result_id}.pdf")
    assert admin_pdf.status_code == 200
    assert admin_pdf.mimetype == "application/pdf"
    export_page = admin_client.get(
        f"/admin/sumber-air?q={source_name.replace(' ', '+')}"
    )
    assert export_page.status_code == 200
    assert b"/admin/ekspor/sumber-air.csv?q=" in export_page.data
    assert b"/admin/ekspor/sumber-air.xlsx?q=" in export_page.data
    csv_response = admin_client.get(
        f"/admin/ekspor/sumber-air.csv?q={source_name}"
    )
    assert csv_response.status_code == 200
    assert csv_response.mimetype == "text/csv"
    csv_text = csv_response.data.decode("utf-8-sig")
    assert source_name in csv_text
    assert "Skor IKA AquaTrace" in csv_text

    xlsx_response = admin_client.get(
        f"/admin/ekspor/sumber-air.xlsx?q={source_name}"
    )
    assert xlsx_response.status_code == 200
    assert xlsx_response.mimetype == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(xlsx_response.data), read_only=True)
    sheet = workbook.active
    assert sheet.max_row >= 2
    assert sheet["B2"].value == source_name
    workbook.close()

    staff = app.test_client()
    assert _login(staff, "petugas@example.test").status_code == 302
    assert staff.get(f"/reports/results/{result_id}.pdf").mimetype == "application/pdf"
