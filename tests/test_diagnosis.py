import re

import pytest

from app import create_app, db
from app.config import thresholds
from app.models import (
    DiagnosisThresholdConfig,
    EntryAction,
    Sample,
    TestResult,
    User,
    WaterSource,
)
from app.services.diagnosis import (
    build_diagnosis_trail,
    evaluate_measurements,
    save_result,
    validate_measurements,
)
from app.services.hasil import result_parameter_context
from app.services.undo import undo_latest_action
from tests.factories import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "diagnosis-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'diagnosis.db'}",
        }
    )
    with application.app_context():
        db.create_all()
        seed_database()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _client_login(client, email="petugas@example.test"):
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


def test_decision_tree_uses_example_threshold_config_and_evaluates_branches():
    assert thresholds.IS_EXAMPLE is True
    assert thresholds.REGULATION_SOURCE is None
    assert (
        thresholds.PH_MIN,
        thresholds.PH_MAX,
        thresholds.KEKERUHAN_MAX_NTU,
        thresholds.TDS_MAX_MGL,
        thresholds.SISA_KLORIN_MIN_MGL,
        thresholds.SISA_KLORIN_MAX_MGL,
    ) == (6.5, 8.5, 3.0, 300.0, 0.2, 0.5)
    cases = (
        ({"ph": 6.4, "kekeruhan_ntu": 1, "tds_mgl": 100, "sisa_klorin_mgl": 0.3}, "TIDAK_LAYAK"),
        ({"ph": 8.6, "kekeruhan_ntu": 1, "tds_mgl": 100, "sisa_klorin_mgl": 0.3}, "TIDAK_LAYAK"),
        ({"ph": 7, "kekeruhan_ntu": 3.1, "tds_mgl": 100, "sisa_klorin_mgl": 0.3}, "WASPADA"),
        ({"ph": 7, "kekeruhan_ntu": 3, "tds_mgl": 301, "sisa_klorin_mgl": 0.3}, "WASPADA"),
        ({"ph": 7, "kekeruhan_ntu": 3, "tds_mgl": 300, "sisa_klorin_mgl": 0.3}, "BERSIH"),
        ({"ph": 7, "kekeruhan_ntu": 3, "tds_mgl": 300, "sisa_klorin_mgl": 0.1}, "WASPADA"),
        ({"ph": 7, "kekeruhan_ntu": 3, "tds_mgl": 300, "sisa_klorin_mgl": 0.6}, "WASPADA"),
    )
    for data, expected in cases:
        verdict, trace = evaluate_measurements(data)
        assert verdict == expected
        assert trace


@pytest.mark.parametrize(
    "field,value",
    [
        ("ph", -0.01),
        ("ph", 14.01),
        ("kekeruhan_ntu", 1000.1),
        ("tds_mgl", -1),
        ("sisa_klorin_mgl", -0.01),
        ("sisa_klorin_mgl", 5.01),
        ("ph", float("nan")),
        ("tds_mgl", float("inf")),
    ],
)
def test_physical_measurement_range_rejects_invalid_values(field, value):
    values = {"ph": 7, "kekeruhan_ntu": 1, "tds_mgl": 100, "sisa_klorin_mgl": 0.3}
    values[field] = value
    with pytest.raises(ValueError):
        validate_measurements(values)


def test_diagnosis_trail_is_lifo_and_result_undo_recalculates_source(app):
    with app.app_context():
        lab = User.query.filter_by(role="petugas_lab").one()
        first = Sample.query.filter_by(id=5).one()
        source = db.session.get(WaterSource, first.source_id)
        first.status = "diproses"
        trail = build_diagnosis_trail(
            {
                "ph": 7.0,
                "kekeruhan_ntu": 1.0,
                "tds_mgl": 100.0,
                "sisa_klorin_mgl": 0.3,
            }
        )
        assert [item["field"] for item in trail.to_list()] == [
            "sisa_klorin_mgl",
            "tds_mgl",
            "kekeruhan_ntu",
            "ph",
        ]
        first_result = save_result(
            first.id,
            lab.id,
            {
                "ph": 7.0,
                "kekeruhan_ntu": 1.0,
                "tds_mgl": 100.0,
                "sisa_klorin_mgl": 0.3,
            },
        )
        assert first_result.vonis == "BERSIH"
        assert first.status == "selesai"
        assert source.status_terakhir == "BERSIH"

        second = Sample.query.filter_by(id=6).one()
        second.source_id = first.source_id
        second.status = "diproses"
        db.session.commit()
        second_result = save_result(
            second.id,
            lab.id,
            {
                "ph": 7.0,
                "kekeruhan_ntu": 12.0,
                "tds_mgl": 100.0,
                "sisa_klorin_mgl": 0.3,
            },
        )
        assert second_result.vonis == "WASPADA"
        assert source.status_terakhir == "WASPADA"
        assert EntryAction.query.filter_by(user_id=lab.id).count() == 2

        undone = undo_latest_action(lab.id)
        assert undone.sample_id == second.id
        assert second.status == "menunggu"
        assert source.status_terakhir == "BERSIH"
        assert TestResult.query.filter_by(sample_id=second.id).count() == 0
        assert EntryAction.query.filter_by(user_id=lab.id).count() == 1


def test_saved_result_keeps_the_threshold_version_used_for_its_screening(app):
    with app.app_context():
        lab = User.query.filter_by(role="petugas_lab").one()
        sample = db.session.get(Sample, 5)
        sample.status = "diproses"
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
        db.session.add(config)
        db.session.commit()
        config_id = config.id
        result = save_result(
            sample.id,
            lab.id,
            {
                "ph": 7,
                "kekeruhan_ntu": 1,
                "tds_mgl": 100,
                "sisa_klorin_mgl": 0.3,
            },
        )
        assert result.threshold_config_id == config_id

        db.session.add(
            DiagnosisThresholdConfig(
                ph_min=7.0,
                ph_max=8.0,
                kekeruhan_max_ntu=2,
                tds_max_mgl=100,
                sisa_klorin_min_mgl=0.3,
                sisa_klorin_max_mgl=0.4,
                catatan="Konfigurasi yang lebih baru.",
            )
        )
        db.session.commit()
        context = result_parameter_context(result)
        assert context["comparison_available"] is True
        assert context["parameters"][0]["comparison"] == "6.5 - 8.5"
        assert context["parameters"][0]["matches"] is True


def test_wizard_validates_inputs_and_saves_result(app):
    client = app.test_client()
    assert _client_login(client).status_code == 302
    wizard_page = client.get("/petugas/diagnosis/5").get_data(as_text=True)
    assert "nilai contoh/belum diverifikasi" in wizard_page
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', wizard_page).group(1)

    bad = client.post(
        "/petugas/diagnosis/5",
        data={"csrf_token": csrf, "field": "ph", "value": "99"},
    )
    assert bad.status_code == 302
    assert "rentang fisik" in client.get(
        "/petugas/diagnosis/5"
    ).get_data(as_text=True)

    for field, value in (
        ("ph", "7"),
        ("kekeruhan_ntu", "1"),
        ("tds_mgl", "100"),
        ("sisa_klorin_mgl", "0.3"),
    ):
        page = client.get("/petugas/diagnosis/5").get_data(as_text=True)
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        response = client.post(
            "/petugas/diagnosis/5",
            data={"csrf_token": csrf, "field": field, "value": value},
        )
        assert response.status_code == 302

    review = client.get("/petugas/diagnosis/5")
    assert b"BERSIH" in review.data
    csrf = re.search(
        r'name="csrf_token" value="([^"]+)"',
        review.get_data(as_text=True),
    ).group(1)
    saved = client.post(
        "/petugas/diagnosis/5",
        data={"csrf_token": csrf, "action": "save"},
    )
    assert saved.status_code == 302
    with app.app_context():
        sample = db.session.get(Sample, 5)
        assert sample.status == "selesai"
        assert sample.test_results[0].vonis == "BERSIH"
        result_id = sample.test_results[0].id
        source_id = sample.source_id

    staff_history = client.get(f"/petugas/sumber/{source_id}/riwayat")
    assert "nilai contoh/belum diverifikasi" in staff_history.get_data(as_text=True)
    resident_client = app.test_client()
    assert _client_login(resident_client, "warga@example.test").status_code == 302
    resident_result = resident_client.get("/warga/sampel/5")
    assert "Pembanding standar belum tersedia" in resident_result.get_data(
        as_text=True
    )
    report = client.get(f"/reports/results/{result_id}.pdf")
    assert report.status_code == 200
    assert report.mimetype == "application/pdf"
