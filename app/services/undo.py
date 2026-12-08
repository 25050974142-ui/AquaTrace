import json
from dataclasses import dataclass
from datetime import date, datetime

from app import db
from app.ds.stack import Stack
from app.models import EntryAction, Sample, TestResult, WaterSource
from app.services.lab_activity import record_lab_activity

ACTION_LABELS = {
    "simpan_hasil": "Simpan hasil uji",
    "koreksi_hasil": "Koreksi hasil uji",
    "hapus_hasil": "Hapus hasil uji",
}


@dataclass(frozen=True)
class UndoOutcome:
    action: str
    result_id: int
    sample_id: int | None


def action_label(action):
    """Return a readable label for a persisted undo action."""
    return ACTION_LABELS.get(action, action.replace("_", " ").capitalize())


def build_undo_stack(user_id):
    """Build the user's undo stack in chronological database order."""
    actions = (
        EntryAction.query.filter_by(user_id=user_id)
        .order_by(EntryAction.created_at.asc(), EntryAction.id.asc())
        .all()
    )
    stack = Stack()
    for action in actions:
        stack.push(action)
    return stack


def record_action(user_id, action, payload):
    """Persist an undo action in the same transaction as its caller."""
    entry = EntryAction(
        user_id=user_id,
        aksi=action,
        payload_json=json.dumps(payload, separators=(",", ":"), sort_keys=True),
    )
    db.session.add(entry)
    return entry


def snapshot_test_result(result):
    """Serialize a complete result row for correction/delete undo."""
    return {
        "id": result.id,
        "sample_id": result.sample_id,
        "source_id": result.source_id,
        "ph": result.ph,
        "kekeruhan_ntu": result.kekeruhan_ntu,
        "tds_mgl": result.tds_mgl,
        "sisa_klorin_mgl": result.sisa_klorin_mgl,
        "vonis": result.vonis,
        "jejak_keputusan": result.jejak_keputusan,
        "sumber_data": result.sumber_data,
        "referensi": result.referensi,
        "tanggal_pengambilan": (
            result.tanggal_pengambilan.isoformat()
            if result.tanggal_pengambilan
            else None
        ),
        "diuji_oleh": result.diuji_oleh,
        "review_status": result.review_status,
        "reviewed_by": result.reviewed_by,
        "reviewed_at": result.reviewed_at.isoformat() if result.reviewed_at else None,
        "review_note": result.review_note,
        "threshold_config_id": result.threshold_config_id,
        "created_at": result.created_at.isoformat(),
    }


def recalculate_source_status(source):
    """Synchronize the source's lab status with its latest classified result."""
    latest = (
        TestResult.query.filter_by(source_id=source.id)
        .filter(TestResult.vonis.isnot(None))
        .order_by(TestResult.created_at.desc(), TestResult.id.desc())
        .first()
    )
    source.status_terakhir = latest.vonis if latest else "belum_diuji"


def _result_from_snapshot(snapshot):
    values = dict(snapshot)
    if values.get("tanggal_pengambilan"):
        values["tanggal_pengambilan"] = date.fromisoformat(
            values["tanggal_pengambilan"]
        )
    if values.get("reviewed_at"):
        values["reviewed_at"] = datetime.fromisoformat(values["reviewed_at"])
    values["created_at"] = datetime.fromisoformat(values["created_at"])
    return TestResult(**values)


def _undo_action(action):
    try:
        payload = json.loads(action.payload_json)
        if action.aksi == "simpan_hasil":
            sample_id = int(payload["sample_id"])
            result_id = int(payload["result_id"])
            sample = (
                Sample.query.filter_by(id=sample_id, status="selesai")
                .with_for_update()
                .first()
            )
            result = (
                TestResult.query.filter_by(id=result_id, sample_id=sample_id)
                .with_for_update()
                .first()
            )
            if sample is None or result is None:
                raise ValueError("Hasil tidak dapat diurungkan karena status sudah berubah.")
            source = (
                WaterSource.query.filter_by(id=sample.source_id)
                .with_for_update()
                .first()
            )
            if source is None:
                raise ValueError("Sumber air untuk hasil ini tidak ditemukan.")
            db.session.delete(result)
            sample.status = "menunggu"
            sample_id_outcome = sample.id
            source_id = source.id
        elif action.aksi == "koreksi_hasil":
            result_id = int(payload["result_id"])
            source_id = int(payload["source_id"])
            result = (
                TestResult.query.filter_by(id=result_id, source_id=source_id)
                .with_for_update()
                .first()
            )
            if result is None:
                raise ValueError("Hasil koreksi tidak ditemukan; aksi Undo dibatalkan.")
            source = (
                WaterSource.query.filter_by(id=source_id).with_for_update().first()
            )
            if source is None:
                raise ValueError("Sumber air untuk hasil ini tidak ditemukan.")
            before = payload["before"]
            for field in (
                "ph",
                "kekeruhan_ntu",
                "tds_mgl",
                "sisa_klorin_mgl",
                "vonis",
                "jejak_keputusan",
                "review_status",
                "reviewed_by",
                "review_note",
            ):
                setattr(
                    result,
                    field,
                    before.get(field, "menunggu_telaah" if field == "review_status" else None),
                )
                if field == "reviewed_by" and before.get("reviewed_by") is not None:
                    result.reviewed_by = before["reviewed_by"]
            result.reviewed_at = (
                datetime.fromisoformat(before["reviewed_at"])
                if before.get("reviewed_at")
                else None
            )
            sample_id_outcome = result.sample_id
        elif action.aksi == "hapus_hasil":
            before = payload["result"]
            result_id = int(before["id"])
            source_id = int(before["source_id"])
            if db.session.get(TestResult, result_id) is not None:
                raise ValueError("ID hasil telah digunakan; aksi Undo penghapusan dibatalkan.")
            sample_id_outcome = before["sample_id"]
            sample = None
            if sample_id_outcome is not None:
                sample = (
                    Sample.query.filter_by(id=sample_id_outcome)
                    .with_for_update()
                    .first()
                )
                if sample is None:
                    raise ValueError("Sampel hasil yang dihapus tidak ditemukan.")
                if TestResult.query.filter_by(sample_id=sample.id).first() is not None:
                    raise ValueError("Sampel sudah memiliki hasil uji lain; Undo dibatalkan.")
            source = (
                WaterSource.query.filter_by(id=source_id).with_for_update().first()
            )
            if source is None:
                raise ValueError("Sumber air untuk hasil ini tidak ditemukan.")
            restored = _result_from_snapshot(before)
            db.session.add(restored)
            if sample is not None:
                sample.status = payload["sample_status"]
        else:
            raise ValueError(f"Jenis aksi Undo tidak dikenali: {action.aksi}.")

        db.session.flush()
        recalculate_source_status(source)
        if action.aksi == "simpan_hasil":
            summary = (
                f"Undo menghapus hasil #{result_id} untuk sampel "
                f"#{sample_id_outcome}; sampel kembali menunggu."
            )
            activity_result_id = None
        elif action.aksi == "koreksi_hasil":
            summary = f"Undo memulihkan nilai sebelumnya pada hasil #{result_id}."
            activity_result_id = result_id
        else:
            summary = f"Undo memulihkan hasil #{result_id} yang sebelumnya dihapus."
            activity_result_id = result_id
        record_lab_activity(
            "hasil_diurungkan",
            summary,
            actor_id=action.user_id,
            sample_id=sample_id_outcome,
            test_result_id=activity_result_id,
        )
        db.session.delete(action)
        db.session.commit()
        return UndoOutcome(action.aksi, result_id, sample_id_outcome)
    except Exception:
        db.session.rollback()
        raise


def undo_latest_action(user_id):
    """Undo the user's most recent saved, corrected, or deleted test result."""
    action = (
        EntryAction.query.filter_by(user_id=user_id)
        .order_by(EntryAction.created_at.desc(), EntryAction.id.desc())
        .with_for_update()
        .first()
    )
    if action is None:
        return None
    try:
        json.loads(action.payload_json)
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError("Data aksi Undo tidak valid.") from error
    return _undo_action(action)


def undo_latest_result(user_id):
    """Compatibility wrapper for callers expecting the saved sample row."""
    action = (
        EntryAction.query.filter_by(user_id=user_id, aksi="simpan_hasil")
        .order_by(EntryAction.created_at.desc(), EntryAction.id.desc())
        .with_for_update()
        .first()
    )
    if action is None:
        return None
    outcome = _undo_action(action)
    return db.session.get(Sample, outcome.sample_id)
