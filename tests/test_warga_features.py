import json
import re
import uuid

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import (
    DiagnosisThresholdConfig,
    LabActivityLog,
    Region,
    Sample,
    TestResult,
    User,
    WaterSource,
)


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


def _create_app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "warga-feature-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'warga-features.db'}",
        }
    )
    with application.app_context():
        db.create_all()
        db.session.add_all(
            [
                User(
                    nama=name,
                    email=email,
                    password_hash=generate_password_hash("test-only-password"),
                    role="warga",
                    aktif=True,
                )
                for name, email in (
                    ("Warga Satu", "satu@warga.test"),
                    ("Warga Dua", "dua@warga.test"),
                )
            ]
        )
        db.session.add(
            User(
                nama="Petugas Lab",
                email="lab@warga.test",
                password_hash=generate_password_hash("test-only-password"),
                role="petugas_lab",
                aktif=True,
            )
        )
        db.session.commit()
    return application


def test_map_search_uses_owned_and_verified_sources_with_real_coordinates(tmp_path):
    application = _create_app(tmp_path)
    with application.app_context():
        warga_one = User.query.filter_by(email="satu@warga.test").one()
        warga_two = User.query.filter_by(email="dua@warga.test").one()
        region = Region(nama="Wilayah Peta", level="kecamatan")
        db.session.add(region)
        db.session.flush()
        public_source = WaterSource(
            nama="Sumber Publik Terpetakan",
            tipe="mata_air",
            region_id=region.id,
            lat=-7.25,
            lng=112.75,
            status_verifikasi="terverifikasi",
            dibuat_oleh=warga_one.id,
        )
        private_source = WaterSource(
            nama="Sumber Privat Menunggu",
            tipe="sumur",
            lat=-7.3,
            lng=112.8,
            status_verifikasi="menunggu",
            dibuat_oleh=warga_two.id,
        )
        own_pending_source = WaterSource(
            nama="Sumber Milik Saya Menunggu",
            tipe="sumur",
            lat=None,
            lng=None,
            status_verifikasi="menunggu",
            dibuat_oleh=warga_one.id,
        )
        db.session.add_all([public_source, private_source, own_pending_source])
        db.session.commit()
        public_source_id = public_source.id
        own_pending_source_id = own_pending_source.id

    client = application.test_client()
    assert _login(client, "satu@warga.test").status_code == 302
    response = client.get("/warga/terdekat")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Sumber Publik Terpetakan" in html
    assert "Sumber Privat Menunggu" not in html
    assert "Sumber Milik Saya Menunggu" in html
    assert "-7.25" in html and "112.75" in html
    assert "data-citizen-source-map" in html
    assert "data-source-view=\"list\"" in html

    own_pending = client.get("/warga/terdekat?status_verifikasi=menunggu")
    own_pending_html = own_pending.get_data(as_text=True)
    map_json = re.search(
        r'<script type="application/json" data-citizen-source-data>(.*?)</script>',
        own_pending_html,
    ).group(1)
    map_sources = json.loads(map_json)
    assert [source["name"] for source in map_sources] == [
        "Sumber Milik Saya Menunggu"
    ]
    assert public_source_id != own_pending_source_id


def test_citizen_navigation_report_form_and_map_defaults(tmp_path):
    application = _create_app(tmp_path)
    client = application.test_client()
    assert _login(client, "satu@warga.test").status_code == 302

    dashboard = client.get("/warga/dashboard").get_data(as_text=True)
    assert all(
        label in dashboard
        for label in ("Beranda", "Laporkan Sumber", "Kirim Sampel", "Cari Lokasi")
    )
    assert 'href="/warga/sampel/baru">Kirim Sampel</a>' in dashboard
    assert 'href="/warga/terdekat">Cari Lokasi</a>' in dashboard
    assert dashboard.count('aria-label="Menu warga"') == 1
    public = client.get("/publik").get_data(as_text=True)
    assert 'href="/warga/sumber/baru">Laporkan Kondisi Air</a>' in public

    report_form = client.get("/warga/sumber/baru")
    assert report_form.status_code == 200
    report_html = report_form.get_data(as_text=True)
    assert 'id="nama" name="nama"' in report_html
    assert 'id="lat" name="lat"' in report_html
    assert 'id="lng" name="lng"' in report_html
    assert 'data-geolocation-button' in report_html
    assert report_html.index("data-geolocation-button") < report_html.index(
        'id="source-location-map"'
    )
    assert (
        'data-default-lat="-7.2575" data-default-lng="112.7521" '
        'data-default-zoom="12"'
    ) in report_html
    assert 'class="field-group"' in report_html

    nearby = client.get("/warga/terdekat").get_data(as_text=True)
    assert "Cari lokasi" in nearby
    assert "edge berarah" not in nearby
    assert "Node dan rute" not in nearby
    assert "OpenStreetMap" not in nearby


def test_sample_submission_tracking_is_idempotent_and_private_to_owner(tmp_path):
    application = _create_app(tmp_path)
    with application.app_context():
        owner = User.query.filter_by(email="satu@warga.test").one()
        owner_id = owner.id
        source = WaterSource(
            nama="Sumber Pengajuan",
            tipe="sumur",
            lat=-7.1,
            lng=112.6,
            status_verifikasi="terverifikasi",
            dibuat_oleh=owner.id,
        )
        db.session.add(source)
        db.session.commit()
        source_id = source.id

    client = application.test_client()
    assert _login(client, "satu@warga.test").status_code == 302
    form_html = client.get("/warga/sampel/baru").get_data(as_text=True)
    csrf_token = re.search(r'name="csrf_token" value="([^"]+)"', form_html).group(1)
    submission_key = re.search(
        r'name="submission_key" value="([^"]+)"', form_html
    ).group(1)
    payload = {
        "csrf_token": csrf_token,
        "submission_key": submission_key,
        "source_id": str(source_id),
    }
    first = client.post("/warga/sampel/baru", data=payload)
    assert first.status_code == 302
    second = client.post("/warga/sampel/baru", data=payload)
    assert second.status_code == 302
    sample_id = int(first.location.rsplit("/", 1)[-1])
    assert second.location.endswith(f"/{sample_id}")

    with application.app_context():
        assert Sample.query.filter_by(
            diajukan_oleh=owner_id, source_id=source_id
        ).count() == 1

    status = client.get(f"/api/warga/samples/{sample_id}/status")
    assert status.status_code == 200
    assert status.json["data"]["status"] == "menunggu"
    assert status.json["data"]["queue_position"] == 1
    assert status.json["data"]["timeline"][0]["label"] == "Pengajuan dikirim"
    assert f"#{sample_id}" in client.get("/warga/sampel").get_data(as_text=True)

    other = application.test_client()
    assert _login(other, "dua@warga.test").status_code == 302
    assert other.get(f"/warga/sampel/{sample_id}").status_code == 404
    assert other.get(f"/api/warga/samples/{sample_id}/status").status_code == 404
    assert "Sumber Pengajuan" not in other.get("/warga/sampel").get_data(
        as_text=True
    )


def test_result_detail_uses_saved_threshold_and_hides_unvalidated_public_result(tmp_path):
    application = _create_app(tmp_path)
    with application.app_context():
        owner = User.query.filter_by(email="satu@warga.test").one()
        source = WaterSource(
            nama="Sumber Hasil",
            tipe="sungai",
            lat=-7.2,
            lng=112.7,
            status_verifikasi="terverifikasi",
            dibuat_oleh=owner.id,
        )
        config = DiagnosisThresholdConfig(
            ph_min=6.5,
            ph_max=8.5,
            kekeruhan_max_ntu=3.0,
            tds_max_mgl=300.0,
            sisa_klorin_min_mgl=0.2,
            sisa_klorin_max_mgl=0.5,
            catatan=(
                "Preset: air_minum_permenkes | Basis: Permenkes No. 2 Tahun 2023 "
                "(perlu verifikasi manusia; bukan klaim baku mutu)"
            ),
        )
        db.session.add_all([source, config])
        db.session.flush()
        sample = Sample(
            source_id=source.id,
            diajukan_oleh=owner.id,
            asal="warga",
            status="selesai",
            submission_key=str(uuid.uuid4()),
        )
        db.session.add(sample)
        db.session.flush()
        result = TestResult(
            sample_id=sample.id,
            source_id=source.id,
            ph=7.2,
            tds_mgl=180,
            kekeruhan_ntu=None,
            sisa_klorin_mgl=None,
            vonis="BERSIH",
            jejak_keputusan="uji",
            diuji_oleh=User.query.filter_by(role="petugas_lab").one().id,
            review_status="menunggu_telaah",
            threshold_config_id=config.id,
        )
        db.session.add(result)
        db.session.flush()
        result_id = result.id
        sample_id = sample.id
        config_id = config.id
        db.session.add(
            DiagnosisThresholdConfig(
                ph_min=7.0,
                ph_max=8.0,
                kekeruhan_max_ntu=2,
                tds_max_mgl=100,
                sisa_klorin_min_mgl=0.3,
                sisa_klorin_max_mgl=0.4,
                catatan="Konfigurasi baru, bukan snapshot hasil lama.",
            )
        )
        db.session.commit()

    owner_client = application.test_client()
    assert _login(owner_client, "satu@warga.test").status_code == 302
    owner_page = owner_client.get(f"/warga/hasil/{result_id}")
    assert owner_page.status_code == 200
    owner_html = owner_page.get_data(as_text=True)
    assert "Menunggu validasi internal" in owner_html
    assert "hasil ini belum merupakan hasil final tervalidasi" in owner_html.lower()
    assert "6.5 - 8.5" in owner_html
    assert "Kekeruhan" not in owner_html
    assert "Sisa klorin" not in owner_html
    assert "Pembanding tersimpan" in owner_html
    assert owner_html.count('role="meter"') == 2
    assert "Skala visual · bukan baku mutu" in owner_html
    sample_html = owner_client.get(f"/warga/sampel/{sample_id}").get_data(as_text=True)
    assert 'data-sample-stepper' in sample_html
    assert sample_html.count('role="meter"') == 2

    other = application.test_client()
    assert _login(other, "dua@warga.test").status_code == 302
    assert other.get(f"/warga/hasil/{result_id}").status_code == 404

    with application.app_context():
        result = db.session.get(TestResult, result_id)
        assert result.threshold_config_id == config_id
        result.review_status = "tervalidasi_internal"
        result.reviewed_by = User.query.filter_by(role="petugas_lab").one().id
        db.session.commit()

    public_result = other.get(f"/warga/hasil/{result_id}")
    assert public_result.status_code == 200
    assert "Tervalidasi internal" in public_result.get_data(as_text=True)
    assert other.get(f"/warga/sampel/{sample_id}").status_code == 404


def test_sample_timeline_uses_recorded_lab_activities(tmp_path):
    application = _create_app(tmp_path)
    with application.app_context():
        owner = User.query.filter_by(email="satu@warga.test").one()
        lab = User.query.filter_by(role="petugas_lab").one()
        source = WaterSource(
            nama="Sumber Timeline",
            tipe="pdam",
            status_verifikasi="terverifikasi",
            dibuat_oleh=owner.id,
        )
        db.session.add(source)
        db.session.flush()
        sample = Sample(
            source_id=source.id,
            diajukan_oleh=owner.id,
            asal="warga",
            status="diproses",
        )
        db.session.add(sample)
        db.session.flush()
        db.session.add(
            LabActivityLog(
                event_type="pemeriksaan_dimulai",
                actor_id=lab.id,
                sample_id=sample.id,
                summary="Petugas mulai memeriksa sampel.",
            )
        )
        db.session.commit()
        sample_id = sample.id

    client = application.test_client()
    assert _login(client, "satu@warga.test").status_code == 302
    detail = client.get(f"/warga/sampel/{sample_id}").get_data(as_text=True)
    assert "Pengajuan dikirim" in detail
    assert "Pemeriksaan dimulai" in detail
    assert "Sedang diperiksa" in detail
