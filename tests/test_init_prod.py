import pytest
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import (
    DiagnosisThresholdConfig,
    Sample,
    TestResult,
    User,
    WaterQualityParameter,
    WaterSource,
)
from app.config import thresholds
from app.services.diagnosis import get_active_thresholds
from init_prod import _admin_settings, initialize_production_data


def test_admin_settings_requires_all_environment_values():
    with pytest.raises(ValueError, match="ADMIN_EMAIL"):
        _admin_settings({})

    email, name, password = _admin_settings(
        {
            "ADMIN_EMAIL": " ADMIN@EXAMPLE.COM ",
            "ADMIN_NAME": "Administrator",
            "ADMIN_PASSWORD": "secure-test-password",
        }
    )
    assert email == "admin@example.com"
    assert name == "Administrator"
    assert password == "secure-test-password"


def test_production_initialization_is_idempotent_and_creates_no_sample_data(
    tmp_path,
):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'production-init.db'}",
        }
    )
    with app.app_context():
        db.create_all()

    assert initialize_production_data(
        app, "admin@example.com", "AquaTrace Admin", "secure-test-password"
    )
    with app.app_context():
        admin = User.query.filter_by(email="admin@example.com").one()
        admin_id = admin.id
        password_hash = admin.password_hash
        admin.nama = "Updated Name"
        admin.password_hash = generate_password_hash("changed-password")
        db.session.commit()

    assert not initialize_production_data(
        app, "admin@example.com", "AquaTrace Admin", "secure-test-password"
    )
    with app.app_context():
        admin = User.query.filter_by(email="admin@example.com").one()
        assert admin.id == admin_id
        assert admin.nama == "Updated Name"
        assert admin.password_hash != password_hash
        assert admin.role == "admin"
        assert admin.aktif is True
        config = DiagnosisThresholdConfig.query.one()
        assert (
            config.ph_min,
            config.ph_max,
            config.kekeruhan_max_ntu,
            config.tds_max_mgl,
            config.sisa_klorin_min_mgl,
            config.sisa_klorin_max_mgl,
        ) == (6.5, 8.5, 3.0, 300.0, 0.2, 0.5)
        assert WaterQualityParameter.query.count() == 4
        active = get_active_thresholds()
        assert active["KEKERUHAN_MAX_NTU"] == thresholds.KEKERUHAN_MAX_NTU
        assert active["TDS_MAX_MGL"] == thresholds.TDS_MAX_MGL
        assert {
            parameter.code: (parameter.minimum, parameter.maximum, parameter.unit)
            for parameter in WaterQualityParameter.query.all()
        } == {
            "ph": (active["PH_MIN"], active["PH_MAX"], ""),
            "turbidity": (None, active["KEKERUHAN_MAX_NTU"], "NTU"),
            "tds": (None, active["TDS_MAX_MGL"], "mg/L"),
            "residual_chlorine": (
                active["SISA_KLORIN_MIN_MGL"],
                active["SISA_KLORIN_MAX_MGL"],
                "mg/L",
            ),
        }
        assert WaterSource.query.count() == 0
        assert Sample.query.count() == 0
        assert TestResult.query.count() == 0


def test_master_parameters_follow_active_database_thresholds(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'active-thresholds.db'}",
        }
    )
    with app.app_context():
        db.create_all()
    initialize_production_data(
        app, "admin@example.test", "AquaTrace Admin", "secure-test-password"
    )

    with app.app_context():
        db.session.add(
            DiagnosisThresholdConfig(
                ph_min=6.8,
                ph_max=8.2,
                kekeruhan_max_ntu=4.2,
                tds_max_mgl=420.0,
                sisa_klorin_min_mgl=0.1,
                sisa_klorin_max_mgl=0.4,
                catatan="Nilai uji konfigurasi.",
            )
        )
        db.session.commit()

    assert not initialize_production_data(
        app, "admin@example.test", "AquaTrace Admin", "secure-test-password"
    )
    with app.app_context():
        active = get_active_thresholds()
        parameters = {
            parameter.code: (parameter.minimum, parameter.maximum)
            for parameter in WaterQualityParameter.query.all()
        }
        assert parameters == {
            "ph": (active["PH_MIN"], active["PH_MAX"]),
            "turbidity": (None, active["KEKERUHAN_MAX_NTU"]),
            "tds": (None, active["TDS_MAX_MGL"]),
            "residual_chlorine": (
                active["SISA_KLORIN_MIN_MGL"],
                active["SISA_KLORIN_MAX_MGL"],
            ),
        }
