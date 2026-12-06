import re
from math import asin, degrees

import pytest
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Region, Sample, User, WaterSource
from app.services.sumber import EARTH_RADIUS_METERS, find_duplicate_source


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "source-duplicate-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'sumber.db'}",
        }
    )
    with application.app_context():
        db.create_all()
        region = Region(nama="Wilayah Tes", level="kecamatan")
        user = User(
            nama="Warga Tes",
            email="warga-source@example.test",
            password_hash=generate_password_hash("test-only-password"),
            role="warga",
        )
        db.session.add_all([region, user])
        db.session.commit()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _create_source(region_id, **overrides):
    values = {
        "nama": "Sumber Lama",
        "tipe": "sungai",
        "region_id": region_id,
        "lat": 0.0,
        "lng": 0.0,
    }
    values.update(overrides)
    source = WaterSource(**values)
    db.session.add(source)
    db.session.commit()
    return source


def test_find_duplicate_source_matches_normalized_name_in_same_region(app):
    with app.app_context():
        region = Region.query.one()
        existing = _create_source(
            region.id, nama="  Kali   Surabaya  ", tipe="sungai"
        )

        duplicate = find_duplicate_source(
            "kALI surabaya", "sumur", region.id, None, None
        )

        assert duplicate.id == existing.id
        assert find_duplicate_source(
            "Kali Surabaya", "sungai", region.id + 1, 0.0, 0.0
        ) is None


def test_find_duplicate_source_matches_same_type_within_50_meters(app):
    with app.app_context():
        region = Region.query.one()
        existing = _create_source(region.id)
        longitude_at_50_meters = degrees(
            2 * asin(50 / (2 * EARTH_RADIUS_METERS))
        )

        duplicate = find_duplicate_source(
            "Nama Berbeda",
            "sungai",
            region.id,
            0.0,
            longitude_at_50_meters,
        )
        too_far = find_duplicate_source(
            "Nama Berbeda",
            "sungai",
            region.id,
            0.0,
            longitude_at_50_meters * 1.01,
        )
        different_type = find_duplicate_source(
            "Nama Berbeda",
            "sumur",
            region.id,
            0.0,
            0.0,
        )

        assert duplicate.id == existing.id
        assert too_far is None
        assert different_type is None


def _csrf_token(client, path):
    page = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)


def _login_as_warga(client):
    token = _csrf_token(client, "/login")
    response = client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": "warga-source@example.test",
            "password": "test-only-password",
        },
    )
    assert response.status_code == 302


def test_second_duplicate_source_post_does_not_create_source_or_sample(app):
    client = app.test_client()
    _login_as_warga(client)

    with app.app_context():
        region_id = Region.query.one().id
    form_data = {
        "nama": "Sungai Uji Duplikat",
        "tipe": "sungai",
        "region_id": str(region_id),
        "lat": "-7.25",
        "lng": "112.75",
    }
    first = client.post(
        "/warga/sumber/baru",
        data={**form_data, "csrf_token": _csrf_token(client, "/warga/sumber/baru")},
        follow_redirects=True,
    )
    assert first.status_code == 200

    with app.app_context():
        existing = WaterSource.query.one()
        existing_id = existing.id
        existing_name = existing.nama
        source_count = WaterSource.query.count()
        sample_count = Sample.query.count()
        assert existing.status_verifikasi == "menunggu"
        assert Sample.query.one().status == "menunggu"

    second = client.post(
        "/warga/sumber/baru",
        data={
            **form_data,
            "nama": "  sungai   uji duplikat ",
            "csrf_token": _csrf_token(client, "/warga/sumber/baru"),
        },
        follow_redirects=True,
    )

    assert second.status_code == 200
    assert existing_name in second.get_data(as_text=True)
    assert f"ID #{existing_id}" in second.get_data(as_text=True)
    with app.app_context():
        assert WaterSource.query.count() == source_count
        assert Sample.query.count() == sample_count
