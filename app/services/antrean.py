from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app import db
from app.ds.queue import PriorityAwareQueue
from app.models import Sample, WaterSource
from app.services.lab_activity import record_lab_activity


def build_sample_queue():
    """Rebuild FIFO priority lanes from the database, the source of truth."""
    rows = (
        Sample.query.filter_by(status="menunggu", asal="warga")
        .order_by(Sample.prioritas.desc(), Sample.created_at.asc(), Sample.id.asc())
        .options(
            joinedload(Sample.source).joinedload(WaterSource.region),
            joinedload(Sample.submitter),
        )
        .all()
    )
    queue = PriorityAwareQueue()
    for sample in rows:
        queue.enqueue(sample, priority=sample.prioritas)
    return queue


def queue_position(sample_id):
    """Return one-based priority/FIFO position without loading the whole queue."""
    sample = Sample.query.filter_by(
        id=sample_id, status="menunggu", asal="warga"
    ).first()
    if sample is None:
        return None
    same_lane_ahead = Sample.query.filter(
        Sample.status == "menunggu",
        Sample.asal == "warga",
        Sample.prioritas == sample.prioritas,
        or_(
            Sample.created_at < sample.created_at,
            and_(
                Sample.created_at == sample.created_at,
                Sample.id < sample.id,
            ),
        ),
    ).count()
    higher_priority_count = (
        Sample.query.filter_by(status="menunggu", asal="warga", prioritas=True).count()
        if not sample.prioritas
        else 0
    )
    return higher_priority_count + same_lane_ahead + 1


def submit_sample(
    source_id,
    submitter_id,
    priority=False,
    origin="warga",
    submission_key=None,
):
    """Persist a sample and return it; callers decide eligibility/access."""
    if origin != "warga":
        raise ValueError("asal sampel tidak valid")
    if submission_key:
        existing = Sample.query.filter_by(submission_key=submission_key).first()
        if existing is not None:
            if (
                existing.diajukan_oleh != submitter_id
                or existing.source_id != source_id
            ):
                raise ValueError("Kunci pengajuan sudah digunakan.")
            return existing
    sample = Sample(
        source_id=source_id,
        diajukan_oleh=submitter_id,
        asal=origin,
        prioritas=bool(priority),
        status="menunggu",
        submission_key=submission_key,
    )
    try:
        db.session.add(sample)
        db.session.flush()
        record_lab_activity(
            "sampel_diajukan",
            f"Sampel #{sample.id} dari {sample.source.nama} masuk antrean pemeriksaan.",
            actor_id=submitter_id,
            sample_id=sample.id,
        )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if submission_key:
            existing = Sample.query.filter_by(submission_key=submission_key).first()
            if (
                existing is not None
                and existing.diajukan_oleh == submitter_id
                and existing.source_id == source_id
            ):
                return existing
        raise

    from app.services.notifikasi import notify_lab_sample_waiting

    notify_lab_sample_waiting(sample)
    return sample


def process_next_sample(actor_id=None):
    """Atomically claim the next sample; priority then FIFO.

    On SQLite the ordered scalar subquery and conditional UPDATE are one
    database statement. SQLite serializes writers, and `status='menunggu'`
    ensures a concurrent worker cannot claim a row already changed to
    `diproses`. On MySQL, SELECT FOR UPDATE locks the selected row.
    """
    dialect = db.session.get_bind().dialect.name
    try:
        if dialect == "mysql":
            sample = (
                Sample.query.filter_by(status="menunggu", asal="warga")
                .order_by(Sample.prioritas.desc(), Sample.created_at.asc(), Sample.id.asc())
                .with_for_update()
                .first()
            )
            if sample is None:
                db.session.rollback()
                return None
            sample.status = "diproses"
            record_lab_activity(
                "pemeriksaan_dimulai",
                f"Pemeriksaan sampel #{sample.id} dari {sample.source.nama} dimulai.",
                actor_id=actor_id,
                sample_id=sample.id,
            )
            db.session.commit()
            return sample

        candidate_id = (
            select(Sample.id)
            .where(Sample.status == "menunggu", Sample.asal == "warga")
            .order_by(Sample.prioritas.desc(), Sample.created_at.asc(), Sample.id.asc())
            .limit(1)
            .scalar_subquery()
        )
        claimed_id = db.session.execute(
            update(Sample)
            .where(Sample.id == candidate_id, Sample.status == "menunggu")
            .values(status="diproses")
            .returning(Sample.id)
        ).scalar_one_or_none()
        if claimed_id is None:
            db.session.rollback()
            return None
        sample = db.session.get(Sample, claimed_id)
        record_lab_activity(
            "pemeriksaan_dimulai",
            f"Pemeriksaan sampel #{sample.id} dari {sample.source.nama} dimulai.",
            actor_id=actor_id,
            sample_id=sample.id,
        )
        db.session.commit()
        return sample
    except Exception:
        db.session.rollback()
        raise


def reopen_sample(sample_id):
    """Return a previously processed sample to the waiting queue."""
    sample = db.session.get(Sample, sample_id)
    if sample is None or sample.status != "diproses":
        return False
    sample.status = "menunggu"
    db.session.commit()
    return True
