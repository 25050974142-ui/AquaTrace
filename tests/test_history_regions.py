import re
from datetime import date, datetime

import pytest

from app import create_app, db
from app.models import Region, Sample, TestResult, User, WaterSource
from app.services.riwayat import (
    build_source_history,
    correct_history_entry,
    delete_history_entry,
    search_history,
)
from app.services.wilayah import build_region_tree, region_dashboard_data
from app.services.undo import undo_latest_action
from tests.factories import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "history-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'history.db'}",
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
    response = client.get("/login")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', response.get_data(as_text=True)
    ).group(1)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": "test-only-password",
        },
    )


def test_linked_list_history_search_correct_delete_and_recalculate(app):
    with app.app_context():
        source = WaterSource.query.filter_by(nama="Sumber Simulasi 07").one()
        lab = User.query.filter_by(role="petugas_lab").one()
        TestResult.query.filter_by(source_id=source.id).delete(
            synchronize_session=False
        )
        samples = []
        for index in range(2):
            sample = Sample(
                source_id=source.id,
                asal="warga",
                prioritas=False,
                status="selesai",
            )
            db.session.add(sample)
            db.session.flush()
            samples.append(sample)
        first = TestResult(
            sample_id=samples[0].id,
            source_id=source.id,
            ph=7.0,
            kekeruhan_ntu=1.0,
            tds_mgl=100,
            vonis="BERSIH",
            jejak_keputusan="hasil awal",
            diuji_oleh=lab.id,
            created_at=datetime(2025, 1, 1),
        )
        second = TestResult(
            sample_id=samples[1].id,
            source_id=source.id,
            ph=7.0,
            kekeruhan_ntu=10.0,
            tds_mgl=100,
            vonis="WASPADA",
            jejak_keputusan="hasil berikutnya",
            diuji_oleh=lab.id,
            created_at=datetime(2025, 1, 2),
        )
        db.session.add_all([first, second])
        source.status_terakhir = "WASPADA"
        db.session.commit()
        first_id, second_id = first.id, second.id
        sample_ids = [item.id for item in samples]

        history = build_source_history(source.id)
        assert history.length() == 2
        assert [item.id for item in history.traverse()] == [first_id, second_id]
        assert search_history(source.id, second_id).vonis == "WASPADA"

        corrected = correct_history_entry(
            source.id,
            second_id,
            {"ph": 7, "kekeruhan_ntu": 1, "tds_mgl": 100, "sisa_klorin_mgl": 0.3},
        )
        assert corrected.vonis == "BERSIH"
        assert source.status_terakhir == "BERSIH"

        deleted = delete_history_entry(source.id, second_id)
        assert deleted.id == second_id
        assert source.status_terakhir == "BERSIH"
        assert db.session.get(Sample, sample_ids[1]).status == "menunggu"
        assert build_source_history(source.id).length() == 1

        delete_history_entry(source.id, first_id)
        assert source.status_terakhir == "belum_diuji"
        assert search_history(source.id, first_id) is None


def test_correction_undo_restores_measurements_diagnosis_and_source_status(app):
    with app.app_context():
        source = WaterSource.query.filter_by(nama="Sumber Simulasi 07").one()
        lab = User.query.filter_by(role="petugas_lab").one()
        TestResult.query.filter_by(source_id=source.id).delete(
            synchronize_session=False
        )
        sample = Sample(
            source_id=source.id,
            asal="warga",
            status="selesai",
        )
        db.session.add(sample)
        db.session.flush()
        result = TestResult(
            sample_id=sample.id,
            source_id=source.id,
            ph=7.0,
            kekeruhan_ntu=1.0,
            tds_mgl=100.0,
            sisa_klorin_mgl=0.3,
            vonis="BERSIH",
            jejak_keputusan="catatan diagnosis sebelumnya",
            sumber_data="lab",
            tanggal_pengambilan=date(2025, 1, 1),
            diuji_oleh=lab.id,
            created_at=datetime(2025, 1, 1),
        )
        db.session.add(result)
        source.status_terakhir = "BERSIH"
        db.session.commit()
        source_id, result_id, lab_id = source.id, result.id, lab.id

        corrected = correct_history_entry(
            source_id,
            result_id,
            {"ph": 6.4, "kekeruhan_ntu": 1, "tds_mgl": 100, "sisa_klorin_mgl": 0.3},
            lab_id,
        )
        assert corrected.vonis == "TIDAK_LAYAK"
        assert source.status_terakhir == "TIDAK_LAYAK"

    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    page = client.get("/petugas/riwayat-entri")
    assert b"Perubahan terakhir: Koreksi hasil uji" in page.data
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)
    ).group(1)
    undone = client.post(
        "/petugas/riwayat-entri/undo",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert b"Koreksi entri #" in undone.data

    with app.app_context():
        restored = db.session.get(TestResult, result_id)
        source = db.session.get(WaterSource, source_id)
        assert restored.ph == 7.0
        assert restored.kekeruhan_ntu == 1.0
        assert restored.tds_mgl == 100.0
        assert restored.sisa_klorin_mgl == 0.3
        assert restored.vonis == "BERSIH"
        assert restored.jejak_keputusan == "catatan diagnosis sebelumnya"
        assert restored.tanggal_pengambilan == date(2025, 1, 1)
        assert source.status_terakhir == "BERSIH"


def test_correction_resets_internal_review_and_undo_restores_it(app):
    with app.app_context():
        source = WaterSource.query.filter_by(nama="Sumber Simulasi 07").one()
        lab = User.query.filter_by(role="petugas_lab").one()
        admin = User.query.filter_by(role="admin").one()
        sample = Sample(source_id=source.id, asal="warga", status="selesai")
        db.session.add(sample)
        db.session.flush()
        reviewed_at = datetime(2025, 1, 3, 10, 30)
        result = TestResult(
            sample_id=sample.id,
            source_id=source.id,
            ph=7.0,
            kekeruhan_ntu=1.0,
            tds_mgl=100.0,
            sisa_klorin_mgl=0.3,
            vonis="BERSIH",
            jejak_keputusan="hasil awal",
            diuji_oleh=lab.id,
            review_status="tervalidasi_internal",
            reviewed_by=admin.id,
            reviewed_at=reviewed_at,
            review_note="Telaah internal selesai.",
        )
        db.session.add(result)
        db.session.commit()
        source_id, result_id, lab_id = source.id, result.id, lab.id

        correct_history_entry(
            source_id,
            result_id,
            {"ph": 7.1, "kekeruhan_ntu": 1, "tds_mgl": 100, "sisa_klorin_mgl": 0.3},
            lab_id,
        )
        assert result.review_status == "menunggu_telaah"
        assert result.reviewed_by is None
        assert result.reviewed_at is None
        assert result.review_note is None

        undo_latest_action(lab_id)
        restored = db.session.get(TestResult, result_id)
        assert restored.review_status == "tervalidasi_internal"
        assert restored.reviewed_by == admin.id
        assert restored.reviewed_at == reviewed_at
        assert restored.review_note == "Telaah internal selesai."


def test_delete_undo_restores_result_sample_and_source_status(app):
    with app.app_context():
        source = WaterSource.query.filter_by(nama="Sumber Simulasi 07").one()
        lab = User.query.filter_by(role="petugas_lab").one()
        TestResult.query.filter_by(source_id=source.id).delete(
            synchronize_session=False
        )
        samples = [
            Sample(source_id=source.id, asal="warga", status="selesai")
            for _ in range(2)
        ]
        db.session.add_all(samples)
        db.session.flush()
        previous = TestResult(
            sample_id=samples[0].id,
            source_id=source.id,
            ph=7.0,
            kekeruhan_ntu=1.0,
            tds_mgl=100.0,
            vonis="BERSIH",
            jejak_keputusan="hasil sebelumnya",
            sumber_data="lab",
            diuji_oleh=lab.id,
            created_at=datetime(2025, 1, 1),
        )
        deleted = TestResult(
            sample_id=samples[1].id,
            source_id=source.id,
            ph=6.5,
            kekeruhan_ntu=12.0,
            tds_mgl=120.0,
            vonis="WASPADA",
            jejak_keputusan="hasil yang dihapus",
            sumber_data="lab",
            referensi="catatan yang ikut dipulihkan",
            tanggal_pengambilan=date(2025, 1, 2),
            diuji_oleh=lab.id,
            created_at=datetime(2025, 1, 2),
        )
        db.session.add_all([previous, deleted])
        source.status_terakhir = "WASPADA"
        db.session.commit()
        source_id, result_id, sample_id, lab_id = (
            source.id,
            deleted.id,
            samples[1].id,
            lab.id,
        )

        removed = delete_history_entry(source_id, result_id, lab_id)
        assert removed.id == result_id
        assert db.session.get(Sample, sample_id).status == "menunggu"
        assert source.status_terakhir == "BERSIH"

        outcome = undo_latest_action(lab_id)
        assert outcome.action == "hapus_hasil"
        assert outcome.result_id == result_id
        assert db.session.get(Sample, sample_id).status == "selesai"
        restored = db.session.get(TestResult, result_id)
        assert restored is not None
        assert restored.ph == 6.5
        assert restored.kekeruhan_ntu == 12.0
        assert restored.tds_mgl == 120.0
        assert restored.vonis == "WASPADA"
        assert restored.jejak_keputusan == "hasil yang dihapus"
        assert restored.referensi == "catatan yang ikut dipulihkan"
        assert restored.tanggal_pengambilan == date(2025, 1, 2)
        assert source.status_terakhir == "WASPADA"


def test_recursive_region_tree_counts_contaminated_sources_from_database(app):
    with app.app_context():
        tree, total = build_region_tree()
        serialized, serialized_total = region_dashboard_data()
        expected = WaterSource.query.filter_by(status_terakhir="TIDAK_LAYAK").count()

        assert total == expected == 1
        assert serialized_total == total
        assert tree.hitung_tercemar(
            lambda value: value.get("type") == "source" and value["tercemar"]
        ) == expected

        def find_region(node, name):
            if node["type"] == "region" and node["nama"] == name:
                return node
            for child in node["children"]:
                found = find_region(child, name)
                if found:
                    return found
            return None

        region = find_region(serialized, "Jawa Timur")
        assert region is not None
        expected_in_region = WaterSource.query.filter_by(
            region_id=region["id"], status_terakhir="TIDAK_LAYAK"
        ).count()
        assert region["jumlah_tercemar"] == expected_in_region == 0

        def find_source(node, name):
            if node["type"] == "source" and node["nama"] == name:
                return node
            for child in node["children"]:
                found = find_source(child, name)
                if found:
                    return found
            return None

        demo_source = find_source(serialized, "Sumber Simulasi 09")
        assert demo_source is not None
        assert demo_source["is_simulated"] is True
        assert demo_source["region_known"] is False
        assert demo_source["status"] == "TIDAK_LAYAK"


def test_staff_and_resident_history_pages(app):
    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    staff_page = client.get("/petugas/sumber/7/riwayat")
    assert staff_page.status_code == 200
    assert b"Hasil uji berurutan" in staff_page.data

    client.post("/logout", data={"csrf_token": _csrf(client)})
    assert _login(client, "warga@example.test").status_code == 302
    public_history = client.get("/warga/sumber/7/riwayat")
    assert public_history.status_code == 200
    assert b"Sumber Simulasi 07" in public_history.data

    client.post("/logout", data={"csrf_token": _csrf(client)})
    assert _login(client, "admin@example.test").status_code == 302
    dashboard = client.get("/admin/dashboard")
    assert dashboard.status_code == 200
    assert b"Dashboard wilayah" in dashboard.data
    assert b"Jawa Timur" in dashboard.data


def _csrf(client):
    response = client.get("/")
    return re.search(
        r'name="csrf_token" value="([^"]+)"', response.get_data(as_text=True)
    ).group(1)
