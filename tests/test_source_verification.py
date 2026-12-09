import re
from datetime import date, datetime

import pytest
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Region, RiverEdge, TestResult, User, WaterSource
from app.services.ika import build_ika_analytics
from app.services.jaringan import nearest_clean_source, trace_downstream


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "source-verification-test-secret",
            "SQLALCHEMY_DATABASE_URI": (
                f"sqlite:///{tmp_path / 'source-verification.db'}"
            ),
        }
    )
    with application.app_context():
        db.create_all()
        region = Region(nama="Wilayah Verifikasi", level="kecamatan")
        db.session.add(region)
        db.session.flush()
        users = [
            User(
                nama=name,
                email=f"{role}@verification.example.test",
                password_hash=generate_password_hash("test-only-password"),
                role=role,
            )
            for role, name in (
                ("admin", "Admin Verifikasi"),
                ("warga", "Warga Verifikasi"),
                ("petugas_lab", "Petugas Verifikasi"),
            )
        ]
        db.session.add_all(users)
        db.session.flush()
        warga = next(user for user in users if user.role == "warga")
        verified = WaterSource(
            nama="Sumber Terverifikasi",
            tipe="sungai",
            region_id=region.id,
            status_verifikasi="terverifikasi",
            status_terakhir="WASPADA",
            dibuat_oleh=warga.id,
        )
        pending = WaterSource(
            nama="Sumber Menunggu",
            tipe="sungai",
            region_id=region.id,
            status_verifikasi="menunggu",
            status_terakhir="BERSIH",
            dibuat_oleh=warga.id,
        )
        rejected = WaterSource(
            nama="Sumber Ditolak",
            tipe="sumur",
            region_id=region.id,
            status_verifikasi="ditolak",
            dibuat_oleh=warga.id,
        )
        db.session.add_all([verified, pending, rejected])
        db.session.flush()
        db.session.add(
            RiverEdge(
                dari_source_id=verified.id,
                ke_source_id=pending.id,
                jarak_km=1.0,
            )
        )
        db.session.commit()
        application.config["verification_test_ids"] = {
            "verified": verified.id,
            "pending": pending.id,
            "rejected": rejected.id,
        }
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _csrf_token(client, path="/"):
    page = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)


def _login(client, role):
    token = _csrf_token(client, "/login")
    response = client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": f"{role}@verification.example.test",
            "password": "test-only-password",
        },
    )
    assert response.status_code == 302


def test_public_views_stats_and_graph_only_include_verified_sources(app):
    client = app.test_client()
    ids = app.config["verification_test_ids"]

    public = client.get("/publik")
    assert public.status_code == 200
    html = public.get_data(as_text=True)
    assert "Sumber Terverifikasi" in html
    assert "Sumber Menunggu" not in html
    assert "Sumber Ditolak" not in html
    assert 'class="public-summary-total"><strong data-count-up="1">1</strong>' in html
    assert 'data-stat="sources" data-value="1"' in client.get("/").get_data(
        as_text=True
    )

    graph = client.get("/api/public/graph")
    assert graph.status_code == 200
    node_names = {node["name"] for node in graph.json["data"]["nodes"]}
    assert node_names == {"Sumber Terverifikasi"}
    assert graph.json["data"]["edges"] == []
    assert client.get(
        f"/api/public/pollution-impact/{ids['pending']}"
    ).status_code == 404

    with app.app_context(), pytest.raises(LookupError):
        trace_downstream(ids["pending"])
    with app.app_context():
        assert nearest_clean_source(ids["verified"]) is None


def test_ika_statistics_only_include_verified_sources(app):
    with app.app_context():
        ids = app.config["verification_test_ids"]
        for source_id in ids.values():
            db.session.add(
                TestResult(
                    source_id=source_id,
                    ph=7.0,
                    kekeruhan_ntu=1.0,
                    tds_mgl=100.0,
                    jejak_keputusan="uji verifikasi",
                    review_status=(
                        "tervalidasi_internal"
                        if source_id == ids["verified"]
                        else "menunggu_telaah"
                    ),
                    created_at=datetime(2026, 12, 6, 10, 0),
                    tanggal_pengambilan=date(2026, 12, 6),
                )
            )
        db.session.commit()

        result = build_ika_analytics(
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 6),
            period="monthly",
        )

        assert result["result_count"] == 1


def test_admin_can_verify_pending_source_and_filter_verification_status(app):
    client = app.test_client()
    ids = app.config["verification_test_ids"]
    _login(client, "admin")

    listing = client.get("/admin/sumber-air")
    listing_html = listing.get_data(as_text=True)
    assert "Sumber Menunggu" in listing_html
    assert "Sumber Ditolak" in listing_html
    assert "Menunggu verifikasi" in listing_html
    assert "Verifikasi" in listing_html and "Tolak" in listing_html

    rejected_filter = client.get("/admin/sumber-air?status_verifikasi=ditolak")
    rejected_html = rejected_filter.get_data(as_text=True)
    assert "Sumber Ditolak" in rejected_html
    assert "Sumber Menunggu" not in rejected_html
    assert "Sumber Terverifikasi" not in rejected_html

    token = _csrf_token(client, "/admin/sumber-air")
    invalid = client.post(
        f"/admin/sumber-air/{ids['pending']}/verifikasi",
        data={"csrf_token": token, "aksi": "approve"},
        follow_redirects=True,
    )
    assert "Aksi verifikasi sumber tidak valid" in invalid.get_data(as_text=True)
    with app.app_context():
        assert (
            db.session.get(WaterSource, ids["pending"]).status_verifikasi
            == "menunggu"
        )

    verified = client.post(
        f"/admin/sumber-air/{ids['pending']}/verifikasi",
        data={
            "csrf_token": _csrf_token(client, "/admin/sumber-air"),
            "aksi": "verifikasi",
        },
        follow_redirects=True,
    )
    assert "berstatus terverifikasi" in verified.get_data(as_text=True)
    public_html = client.get("/publik").get_data(as_text=True)
    assert "Sumber Menunggu" in public_html
    assert "Sumber Ditolak" not in public_html
    graph_names = {
        node["name"]
        for node in client.get("/api/public/graph").json["data"]["nodes"]
    }
    assert graph_names == {"Sumber Terverifikasi", "Sumber Menunggu"}
    rejected = client.post(
        f"/admin/sumber-air/{ids['pending']}/verifikasi",
        data={
            "csrf_token": _csrf_token(client, "/admin/sumber-air"),
            "aksi": "tolak",
        },
        follow_redirects=True,
    )
    assert "berstatus ditolak" in rejected.get_data(as_text=True)
    assert "Sumber Menunggu" not in client.get("/publik").get_data(as_text=True)


def test_verification_post_requires_admin_and_warga_keeps_own_statuses(app):
    client = app.test_client()
    pending_id = app.config["verification_test_ids"]["pending"]
    token = _csrf_token(client, "/login")
    anonymous = client.post(
        f"/admin/sumber-air/{pending_id}/verifikasi",
        data={"csrf_token": token, "aksi": "verifikasi"},
    )
    assert anonymous.status_code == 302

    _login(client, "warga")
    dashboard = client.get("/warga/dashboard").get_data(as_text=True)
    assert "Sumber Menunggu" in dashboard
    assert "Menunggu verifikasi" in dashboard
    assert "Sumber Ditolak" in dashboard
    assert "Ditolak" in dashboard
    denied_for_warga = client.post(
        f"/admin/sumber-air/{pending_id}/verifikasi",
        data={
            "csrf_token": _csrf_token(client, "/warga/sumber/baru"),
            "aksi": "verifikasi",
        },
    )
    assert denied_for_warga.status_code == 403

    client.post(
        "/logout",
        data={"csrf_token": _csrf_token(client, "/warga/sumber/baru")},
    )
    _login(client, "petugas_lab")
    denied_for_staff = client.post(
        f"/admin/sumber-air/{pending_id}/verifikasi",
        data={
            "csrf_token": _csrf_token(client, "/petugas/antrean"),
            "aksi": "verifikasi",
        },
    )
    assert denied_for_staff.status_code == 403
