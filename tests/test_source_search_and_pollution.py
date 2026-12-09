import re
from datetime import date, datetime

import pytest

from app import create_app, db
from app.models import Region, TestResult, User, WaterSource
from app.services.pencarian import search_water_sources
from tests.factories import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "search-pollution-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'search-pollution.db'}",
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
            "password": "test-only-password",
        },
    )


def test_search_combines_filters_and_recursively_includes_region_descendants(app):
    with app.app_context():
        province = Region(nama="Provinsi Pencarian", level="provinsi")
        db.session.add(province)
        db.session.flush()
        city = Region(
            nama="Kota Pencarian", level="kota", parent_id=province.id
        )
        db.session.add(city)
        db.session.flush()
        district = Region(
            nama="Kecamatan Pencarian", level="kecamatan", parent_id=city.id
        )
        db.session.add(district)
        db.session.flush()

        included = WaterSource(
            nama="Sungai Filter Utama",
            tipe="sungai",
            region_id=district.id,
            status_terakhir="WASPADA",
        )
        excluded_by_name = WaterSource(
            nama="Sumur Lain",
            tipe="sumur",
            region_id=city.id,
            status_terakhir="BERSIH",
        )
        untested = WaterSource(
            nama="Sungai Belum Diuji",
            tipe="sungai",
            region_id=district.id,
            status_terakhir="belum_diuji",
        )
        db.session.add_all([included, excluded_by_name, untested])
        db.session.flush()
        db.session.add(
            TestResult(
                source_id=included.id,
                ph=7.4,
                tds_mgl=140,
                kekeruhan_ntu=2.5,
                vonis="WASPADA",
                jejak_keputusan="uji pencarian",
                tanggal_pengambilan=date(2025, 3, 9),
                created_at=datetime(2025, 3, 10, 9, 0),
            )
        )
        db.session.add(
            TestResult(
                source_id=included.id,
                ph=12,
                tds_mgl=900,
                kekeruhan_ntu=90,
                vonis="TIDAK_LAYAK",
                jejak_keputusan="hasil lama",
                tanggal_pengambilan=date(2025, 2, 1),
                created_at=datetime(2025, 2, 1, 9, 0),
            )
        )
        db.session.add(
            TestResult(
                source_id=excluded_by_name.id,
                ph=7.2,
                tds_mgl=120,
                kekeruhan_ntu=1,
                vonis="BERSIH",
                jejak_keputusan="uji pembanding",
                tanggal_pengambilan=date(2025, 3, 9),
                created_at=datetime(2025, 3, 10, 10, 0),
            )
        )
        db.session.commit()
        province_id = province.id

        results = search_water_sources(
            {
                "q": "Filter",
                "region_id": str(province_id),
                "tipe": "sungai",
                "status": "WASPADA",
                "ph_min": "7",
                "ph_max": "8",
                "tds_min": "100",
                "tds_max": "150",
                "kekeruhan_min": "2",
                "kekeruhan_max": "3",
                "date_from": "2025-03-09",
                "date_to": "2025-03-09",
            }
        )
        assert [item.source.nama for item in results] == ["Sungai Filter Utama"]
        assert results[0].status == "WASPADA"

        no_match = search_water_sources(
            {"region_id": str(province_id), "ph_min": "8"}
        )
        assert all(item.source.nama != "Sungai Filter Utama" for item in no_match)
        untested_results = search_water_sources(
            {"region_id": str(province_id), "status": "BELUM_DIUJI"}
        )
        assert "Sungai Belum Diuji" in [item.source.nama for item in untested_results]


@pytest.mark.parametrize(
    "filters",
    [
        {"ph_min": "nan"},
        {"ph_min": "8", "ph_max": "7"},
        {"date_from": "2025-02-01", "date_to": "2025-01-01"},
        {"region_id": "not-an-id"},
    ],
)
def test_search_rejects_invalid_filter_ranges(app, filters):
    with app.app_context(), pytest.raises(ValueError):
        search_water_sources(filters)


def test_public_pollution_endpoint_and_warga_detail_show_upstream_warnings(app):
    with app.app_context():
        sources = WaterSource.query.order_by(WaterSource.id).all()
        upstream_bad, upstream_warning, target = sources[0], sources[2], sources[3]
        upstream_bad.status_terakhir = "TIDAK_LAYAK"
        upstream_warning.status_terakhir = "WASPADA"
        db.session.commit()
        target_id = target.id
        upstream_names = {upstream_bad.nama, upstream_warning.nama}
        upstream_ids = {upstream_bad.id, upstream_warning.id}

    client = app.test_client()
    impact = client.get(f"/api/public/pollution-impact/{target_id}")
    assert impact.status_code == 200
    warnings = impact.json["data"]["potential_impacts"]
    assert {item["upstream_source_name"] for item in warnings} == upstream_names
    assert {item["status"] for item in warnings} == {"WASPADA", "TIDAK_LAYAK"}
    assert {item["route"][0] for item in warnings} == upstream_ids

    public_page = client.get("/publik")
    assert public_page.status_code == 200
    public_html = public_page.get_data(as_text=True)
    assert "Potensi terdampak pencemaran dari hulu" not in public_html
    assert upstream_bad.nama not in public_html

    assert _login(client, "warga@example.test").status_code == 302
    resident_detail = client.get(f"/warga/sumber/{target_id}/riwayat")
    assert resident_detail.status_code == 200
    assert "Potensi terdampak pencemaran dari hulu" in resident_detail.get_data(
        as_text=True
    )


def test_shared_search_is_server_side_on_public_warga_and_admin_pages(app):
    with app.app_context():
        source = WaterSource(
            nama="Sumber Server Search",
            tipe="mata_air",
            status_terakhir="belum_diuji",
            dibuat_oleh=User.query.filter_by(email="warga@example.test").one().id,
        )
        db.session.add(source)
        db.session.commit()

    client = app.test_client()
    public = client.get("/publik?q=Server+Search&tipe=mata_air")
    assert public.status_code == 200
    assert "Sumber Server Search" in public.get_data(as_text=True)
    assert "Sumber Simulasi 01" not in public.get_data(as_text=True)

    assert _login(client, "warga@example.test").status_code == 302
    resident = client.get("/warga/cari-sumber?q=Server+Search&tipe=mata_air")
    assert resident.status_code == 200
    assert "Sumber Server Search" in resident.get_data(as_text=True)

    client.post("/logout", data={"csrf_token": _csrf_token(client, "/warga/cari-sumber")})
    assert _login(client, "admin@example.test").status_code == 302
    admin = client.get("/admin/sumber-air?q=Server+Search&tipe=mata_air")
    assert admin.status_code == 200
    assert "Sumber Server Search" in admin.get_data(as_text=True)
    assert "Sumber Simulasi 01" not in admin.get_data(as_text=True)


def test_admin_source_list_hides_osm_and_keeps_citizen_quality_status(app):
    with app.app_context():
        warga = User.query.filter_by(email="warga@example.test").one()
        db.session.add_all(
            [
                WaterSource(
                    nama="Laporan Warga Tidak Layak",
                    tipe="mata_air",
                    status_verifikasi="menunggu",
                    status_terakhir="TIDAK_LAYAK",
                    sumber_data="laporan",
                    dibuat_oleh=warga.id,
                ),
                WaterSource(
                    nama="Simpul OSM yang Disembunyikan",
                    tipe="sungai",
                    status_verifikasi="terverifikasi",
                    sumber_data="osm",
                ),
            ]
        )
        db.session.commit()

    client = app.test_client()
    assert _login(client, "admin@example.test").status_code == 302
    listing = client.get("/admin/sumber-air").get_data(as_text=True)
    assert "Laporan Warga Tidak Layak" in listing
    assert "Tidak Layak" in listing
    assert "Simpul OSM yang Disembunyikan" not in listing

    export = client.get("/admin/ekspor/sumber-air.csv").get_data(as_text=True)
    assert "Laporan Warga Tidak Layak" in export
    assert "Simpul OSM yang Disembunyikan" not in export


def _csrf_token(client, path):
    page = client.get(path)
    return re.search(
        r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)
    ).group(1)
