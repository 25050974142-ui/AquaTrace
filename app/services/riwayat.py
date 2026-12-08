from app import db
from app.ds.linked_list import LinkedList
from app.models import Sample, TestResult, WaterSource
from app.services.diagnosis import evaluate_measurements, get_active_thresholds
from app.services.lab_activity import record_lab_activity
from app.services.undo import (
    recalculate_source_status,
    record_action,
    snapshot_test_result,
)


def build_source_history(source_id):
    """Build the source's chronological linked-list history from database rows."""
    history = LinkedList(id_getter=lambda result: result.id)
    results = (
        TestResult.query.filter_by(source_id=source_id)
        .order_by(TestResult.created_at.asc(), TestResult.id.asc())
        .all()
    )
    for result in results:
        history.insert_tail(result)
    return history


def search_history(source_id, result_id):
    """Search a source history using LinkedList.search, O(n)."""
    return build_source_history(source_id).search(result_id)


def delete_history_entry(source_id, result_id, user_id=None):
    """Delete one history node, requeue its sample, and recalculate source status."""
    try:
        source = WaterSource.query.filter_by(id=source_id).with_for_update().first()
        if source is None:
            return None
        history = build_source_history(source_id)
        result = history.delete(result_id)
        if result is None:
            return None
        persisted = (
            TestResult.query.filter_by(id=result.id, source_id=source_id)
            .with_for_update()
            .first()
        )
        if persisted is None:
            return None
        if persisted.sumber_data == "publikasi":
            raise ValueError("Hasil publikasi hanya dapat diperbarui melalui data sumbernya.")
        sample = (
            Sample.query.filter_by(id=persisted.sample_id)
            .with_for_update()
            .first()
            if persisted.sample_id is not None
            else None
        )
        if user_id is not None:
            record_action(
                user_id,
                "hapus_hasil",
                {
                    "result": snapshot_test_result(persisted),
                    "sample_status": sample.status if sample is not None else None,
                },
            )
        db.session.delete(persisted)
        if sample is not None:
            sample.status = "menunggu"
        db.session.flush()
        recalculate_source_status(source)
        record_lab_activity(
            "hasil_dihapus",
            (
                f"Hasil #{persisted.id} dari {source.nama} dihapus; "
                "sampel dikembalikan ke antrean."
            ),
            actor_id=user_id,
            sample_id=sample.id if sample is not None else persisted.sample_id,
        )
        db.session.commit()
        return result
    except Exception:
        db.session.rollback()
        raise


def correct_history_entry(source_id, result_id, measurements, user_id=None):
    """Correct a result in-place via LinkedList search and recompute the verdict."""
    try:
        source = WaterSource.query.filter_by(id=source_id).with_for_update().first()
        if source is None:
            return None
        history = build_source_history(source_id)
        result = history.search(result_id)
        if result is None:
            return None
        persisted = (
            TestResult.query.filter_by(id=result.id, source_id=source_id)
            .with_for_update()
            .first()
        )
        if persisted is None:
            return None
        if persisted.sumber_data == "publikasi":
            raise ValueError("Hasil publikasi tidak dapat dikoreksi dengan ambang contoh.")
        before = snapshot_test_result(persisted)
        active_thresholds = get_active_thresholds()
        verdict, trace = evaluate_measurements(measurements, active_thresholds)
        persisted.ph = float(measurements["ph"])
        persisted.kekeruhan_ntu = float(measurements["kekeruhan_ntu"])
        persisted.tds_mgl = float(measurements["tds_mgl"])
        persisted.sisa_klorin_mgl = float(measurements["sisa_klorin_mgl"])
        persisted.vonis = verdict
        persisted.jejak_keputusan = " → ".join(trace)
        persisted.threshold_config_id = active_thresholds["CONFIG_ID"]
        persisted.review_status = "menunggu_telaah"
        persisted.reviewed_by = None
        persisted.reviewed_at = None
        persisted.review_note = None
        if user_id is not None:
            record_action(
                user_id,
                "koreksi_hasil",
                {
                    "result_id": persisted.id,
                    "source_id": persisted.source_id,
                    "before": before,
                },
            )
        db.session.flush()
        recalculate_source_status(source)
        record_lab_activity(
            "hasil_dikoreksi",
            (
                f"Hasil #{persisted.id} dari {source.nama} dikoreksi; "
                "telaah internal diatur ulang."
            ),
            actor_id=user_id,
            sample_id=persisted.sample_id,
            test_result_id=persisted.id,
        )
        db.session.commit()
        return persisted
    except Exception:
        db.session.rollback()
        raise
