from datetime import date, datetime, time
from uuid import UUID, uuid4

from flask import abort, Blueprint, flash, g, redirect, render_template, request, url_for
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app import db
from app.models import LabActivityLog, Region, Sample, TestResult, WaterSource
from app.routes.auth import role_required
from app.services.antrean import queue_position, submit_sample
from app.services.hasil import (
    REVIEW_STATUS_LABELS,
    result_parameter_context,
    warga_can_view_result,
)
from app.services.jaringan import upstream_pollution_impacts
from app.services.lab_activity import record_lab_activity
from app.services.pencarian import region_filter_options, search_water_sources
from app.services.riwayat import build_source_history
from app.services.sumber import find_duplicate_source
from app.services.uploads import remove_source_photo, store_source_photo

warga_bp = Blueprint("warga", __name__, url_prefix="/warga")

SAMPLE_STATUS_LABELS = {
    "menunggu": "Menunggu pemeriksaan",
    "diproses": "Sedang diperiksa",
    "selesai": "Pemeriksaan selesai",
}


def _form_submission_key():
    raw_key = request.form.get("submission_key", "").strip()
    if not raw_key:
        return None
    try:
        return str(UUID(raw_key))
    except ValueError:
        return ""


def _sample_event_label(event_type):
    return {
        "pemeriksaan_dimulai": "Pemeriksaan dimulai",
        "hasil_disimpan": "Hasil pemeriksaan dicatat",
        "hasil_diteliti": "Hasil ditelaah",
        "hasil_dikoreksi": "Hasil dikoreksi dan menunggu telaah ulang",
        "hasil_dihapus": "Hasil dihapus; sampel kembali ke antrean",
        "hasil_diurungkan": "Hasil diurungkan; sampel kembali ke antrean",
    }.get(event_type, "Pembaruan pengajuan")


@warga_bp.route("/sumber/baru", methods=["GET", "POST"])
@role_required("warga")
def sumber_baru():
    if request.method == "POST":
        submission_key = _form_submission_key()
        if submission_key == "":
            flash("Kunci formulir tidak valid. Muat ulang halaman.", "error")
            return redirect(url_for("warga.sumber_baru"))
        if submission_key:
            existing = Sample.query.filter_by(
                submission_key=submission_key
            ).first()
            if existing is not None:
                if existing.diajukan_oleh != g.user.id:
                    abort(404)
                flash(
                    f"Pengajuan ini sudah diterima sebagai sampel #{existing.id}.",
                    "info",
                )
                return redirect(
                    url_for("warga.sampel_detail", sample_id=existing.id)
                )
        try:
            region_id = int(request.form.get("region_id", ""))
            lat = float(request.form.get("lat", ""))
            lng = float(request.form.get("lng", ""))
        except ValueError:
            flash("Wilayah dan koordinat harus berupa nilai yang valid.", "error")
            return redirect(url_for("warga.sumber_baru"))
        nama = request.form.get("nama", "").strip()
        tipe = request.form.get("tipe", "")
        region = db.session.get(Region, region_id)
        if not nama or len(nama) > 160 or region is None:
            flash("Nama sumber atau wilayah tidak valid.", "error")
            return redirect(url_for("warga.sumber_baru"))
        if tipe not in {"sumur", "sungai", "pdam", "mata_air"}:
            flash("Jenis sumber tidak valid.", "error")
            return redirect(url_for("warga.sumber_baru"))
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            flash("Koordinat berada di luar rentang yang valid.", "error")
            return redirect(url_for("warga.sumber_baru"))
        duplicate = find_duplicate_source(nama, tipe, region.id, lat, lng)
        if duplicate is not None:
            flash(
                f"Sumber serupa sudah terdaftar: {duplicate.nama} "
                f"(ID #{duplicate.id}).",
                "error",
            )
            return redirect(url_for("warga.sumber_baru"))
        try:
            foto_path = store_source_photo(request.files.get("foto"))
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("warga.sumber_baru"))
        source = WaterSource(
            nama=nama,
            tipe=tipe,
            region_id=region.id,
            lat=lat,
            lng=lng,
            status_verifikasi="menunggu",
            foto_path=foto_path,
            dibuat_oleh=g.user.id,
        )
        db.session.add(source)
        try:
            db.session.flush()
            sample = Sample(
                source_id=source.id,
                diajukan_oleh=g.user.id,
                asal="warga",
                prioritas=False,
                status="menunggu",
                submission_key=submission_key,
            )
            db.session.add(sample)
            db.session.flush()
            record_lab_activity(
                "sampel_diajukan",
                (
                    f"Sampel #{sample.id} dari {source.nama} masuk antrean "
                    "pemeriksaan."
                ),
                actor_id=g.user.id,
                sample_id=sample.id,
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            remove_source_photo(foto_path)
            existing = (
                Sample.query.filter_by(submission_key=submission_key).first()
                if submission_key
                else None
            )
            if existing is not None and existing.diajukan_oleh == g.user.id:
                flash(
                    f"Pengajuan ini sudah diterima sebagai sampel #{existing.id}.",
                    "info",
                )
                return redirect(
                    url_for("warga.sampel_detail", sample_id=existing.id)
                )
            raise
        except Exception:
            db.session.rollback()
            remove_source_photo(foto_path)
            raise
        from app.services.notifikasi import notify_lab_sample_waiting

        notify_lab_sample_waiting(sample)
        flash(
            f"Sumber air berhasil dilaporkan; sampel #{sample.id} masuk antrean.",
            "success",
        )
        return redirect(url_for("warga.dashboard"))

    return render_template(
        "warga/sumber_baru.html",
        regions=Region.query.order_by(Region.nama).all(),
        submission_key=str(uuid4()),
    )


@warga_bp.get("/dashboard")
@role_required("warga")
def dashboard():
    sources = WaterSource.query.filter_by(dibuat_oleh=g.user.id).order_by(WaterSource.id).all()
    samples = (
        Sample.query.filter_by(diajukan_oleh=g.user.id)
        .order_by(Sample.created_at.desc())
        .all()
    )
    latest_results = {}
    source_ids = [source.id for source in sources]
    if source_ids:
        for result in (
            TestResult.query.filter(TestResult.source_id.in_(source_ids))
            .options(
                joinedload(TestResult.source),
                joinedload(TestResult.sample),
            )
            .order_by(TestResult.created_at.desc(), TestResult.id.desc())
            .all()
        ):
            if (
                result.source_id not in latest_results
                and warga_can_view_result(result, g.user.id)
            ):
                latest_results[result.source_id] = result
    return render_template(
        "warga/dashboard.html",
        sources=sources,
        samples=samples,
        source_count=len(sources),
        waiting_count=sum(sample.status == "menunggu" for sample in samples),
        processing_count=sum(sample.status == "diproses" for sample in samples),
        completed_count=sum(sample.status == "selesai" for sample in samples),
        latest_results=latest_results,
        review_status_labels=REVIEW_STATUS_LABELS,
    )


@warga_bp.get("/cari-sumber")
@role_required("warga")
def cari_sumber():
    try:
        results = search_water_sources(
            request.args,
            verified_only=True,
            owner_id=g.user.id,
            citizen_reports_only=True,
        )
    except ValueError as error:
        flash(str(error), "error")
        results = []
    return render_template(
        "warga/cari_sumber.html",
        results=results,
        regions=region_filter_options(),
        search_filters=request.args,
        potential_impacts=upstream_pollution_impacts(),
        review_status_labels=REVIEW_STATUS_LABELS,
    )


@warga_bp.get("/sampel")
@role_required("warga")
def daftar_sampel():
    filters = {
        "q": request.args.get("q", "").strip(),
        "status": request.args.get("status", "").strip(),
        "date_from": request.args.get("date_from", "").strip(),
        "date_to": request.args.get("date_to", "").strip(),
    }
    if len(filters["q"]) > 160:
        flash("Kata kunci maksimal 160 karakter.", "error")
        filters["q"] = ""
    if filters["status"] not in {"", *SAMPLE_STATUS_LABELS}:
        flash("Filter status pengajuan tidak valid.", "error")
        filters["status"] = ""

    start_date = end_date = None
    try:
        start_date = date.fromisoformat(filters["date_from"]) if filters["date_from"] else None
        end_date = date.fromisoformat(filters["date_to"]) if filters["date_to"] else None
        if start_date and end_date and start_date > end_date:
            raise ValueError
    except ValueError:
        flash("Rentang tanggal pengajuan tidak valid.", "error")
        filters["date_from"] = ""
        filters["date_to"] = ""
        start_date = end_date = None

    query = (
        Sample.query.filter_by(diajukan_oleh=g.user.id)
        .join(WaterSource)
        .options(joinedload(Sample.source).joinedload(WaterSource.region))
    )
    if filters["status"]:
        query = query.filter(Sample.status == filters["status"])
    if filters["q"]:
        escaped = (
            filters["q"].replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        search_terms = [WaterSource.nama.ilike(f"%{escaped}%", escape="\\")]
        sample_id = filters["q"].lstrip("#")
        if sample_id.isdecimal() and len(sample_id) <= 18:
            search_terms.append(Sample.id == int(sample_id))
        query = query.filter(or_(*search_terms))
    if start_date:
        query = query.filter(
            Sample.created_at >= datetime.combine(start_date, time.min)
        )
    if end_date:
        query = query.filter(
            Sample.created_at <= datetime.combine(end_date, time.max)
        )

    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
        flash("Nomor halaman tidak valid.", "error")
    per_page = 20
    total = query.order_by(None).count()
    last_page = max(1, (total + per_page - 1) // per_page)
    page = min(page, last_page)
    samples = (
        query.order_by(Sample.created_at.desc(), Sample.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    sample_ids = [sample.id for sample in samples]
    latest_updates = {}
    if sample_ids:
        for activity in (
            LabActivityLog.query.filter(LabActivityLog.sample_id.in_(sample_ids))
            .order_by(LabActivityLog.created_at.desc(), LabActivityLog.id.desc())
            .all()
        ):
            latest_updates.setdefault(activity.sample_id, activity.created_at)
    latest_results = {}
    if sample_ids:
        for result in (
            TestResult.query.filter(TestResult.sample_id.in_(sample_ids))
            .order_by(TestResult.created_at.desc(), TestResult.id.desc())
            .all()
        ):
            latest_results.setdefault(result.sample_id, result)
    updated_at = {}
    for sample in samples:
        timestamps = [sample.created_at]
        if latest_updates.get(sample.id):
            timestamps.append(latest_updates[sample.id])
        latest_result = latest_results.get(sample.id)
        if latest_result is not None:
            timestamps.append(latest_result.created_at)
        updated_at[sample.id] = max(timestamps)

    return render_template(
        "warga/sampel.html",
        samples=samples,
        filters=filters,
        page=page,
        last_page=last_page,
        total=total,
        updated_at=updated_at,
        latest_results=latest_results,
        sample_status_labels=SAMPLE_STATUS_LABELS,
        review_status_labels=REVIEW_STATUS_LABELS,
    )


@warga_bp.route("/sampel/baru", methods=["GET", "POST"])
@role_required("warga")
def sampel_baru():
    sources = (
        WaterSource.query.filter(
            or_(
                WaterSource.status_verifikasi == "terverifikasi",
                WaterSource.dibuat_oleh == g.user.id,
            )
        )
        .order_by(WaterSource.nama, WaterSource.id)
        .all()
    )
    if request.method == "POST":
        submission_key = _form_submission_key()
        if submission_key == "":
            flash("Kunci formulir tidak valid. Muat ulang halaman.", "error")
            return redirect(url_for("warga.sampel_baru"))
        if submission_key:
            existing = Sample.query.filter_by(
                submission_key=submission_key
            ).first()
            if existing is not None:
                if existing.diajukan_oleh != g.user.id:
                    abort(404)
                flash(
                    f"Pengajuan ini sudah diterima sebagai sampel #{existing.id}.",
                    "info",
                )
                return redirect(
                    url_for("warga.sampel_detail", sample_id=existing.id)
                )
        try:
            source_id = int(request.form.get("source_id", ""))
        except ValueError:
            flash("Pilih sumber air yang valid.", "error")
            return redirect(url_for("warga.sampel_baru"))
        source = WaterSource.query.filter_by(id=source_id).filter(
            or_(
                WaterSource.status_verifikasi == "terverifikasi",
                WaterSource.dibuat_oleh == g.user.id,
            )
        ).first()
        if source is None:
            flash("Sumber air tidak tersedia untuk pengajuan Anda.", "error")
            return redirect(url_for("warga.sampel_baru"))
        active_sample = Sample.query.filter(
            Sample.source_id == source.id,
            Sample.diajukan_oleh == g.user.id,
            Sample.status.in_(("menunggu", "diproses")),
        ).first()
        if active_sample is not None:
            flash(
                f"Pengajuan aktif sudah ada untuk sumber ini (sampel "
                f"#{active_sample.id}).",
                "info",
            )
            return redirect(
                url_for("warga.sampel_detail", sample_id=active_sample.id)
            )
        sample = submit_sample(
            source.id,
            g.user.id,
            priority=request.form.get("prioritas") == "yes",
            submission_key=submission_key,
        )
        flash(f"Sampel #{sample.id} masuk antrean.", "success")
        return redirect(url_for("warga.sampel_detail", sample_id=sample.id))
    try:
        selected_source_id = int(request.args.get("source_id", ""))
    except ValueError:
        selected_source_id = None
    if selected_source_id not in {source.id for source in sources}:
        selected_source_id = None
    return render_template(
        "warga/sampel_baru.html",
        sources=sources,
        selected_source_id=selected_source_id,
        submission_key=str(uuid4()),
    )


@warga_bp.get("/sampel/<int:sample_id>")
@role_required("warga")
def sampel_detail(sample_id):
    sample = Sample.query.filter_by(
        id=sample_id, diajukan_oleh=g.user.id
    ).first_or_404()
    result = TestResult.query.filter_by(sample_id=sample.id).first()
    activities = (
        LabActivityLog.query.filter_by(sample_id=sample.id)
        .options(joinedload(LabActivityLog.actor))
        .order_by(LabActivityLog.created_at, LabActivityLog.id)
        .all()
    )
    timeline = [
        {
            "label": "Pengajuan dikirim",
            "at": sample.created_at,
            "summary": "Pengajuan sampel diterima AquaTrace.",
        }
    ]
    for activity in activities:
        if activity.event_type == "sampel_diajukan":
            continue
        timeline.append(
            {
                "label": _sample_event_label(activity.event_type),
                "at": activity.created_at,
                "summary": activity.summary,
            }
        )
    if result is not None and not any(
        activity.test_result_id == result.id for activity in activities
    ):
        timeline.append(
            {
                "label": "Hasil pemeriksaan dicatat",
                "at": result.created_at,
                "summary": "Hasil pemeriksaan telah disimpan.",
            }
        )
    timeline.sort(key=lambda event: event["at"])
    return render_template(
        "warga/sampel_detail.html",
        sample=sample,
        position=queue_position(sample.id),
        timeline=timeline,
        result=result,
        result_context=result_parameter_context(result) if result else None,
        review_status_labels=REVIEW_STATUS_LABELS,
        sample_status_labels=SAMPLE_STATUS_LABELS,
    )


@warga_bp.get("/hasil/<int:result_id>")
@role_required("warga")
def hasil_detail(result_id):
    result = (
        TestResult.query.options(
            joinedload(TestResult.source).joinedload(WaterSource.region),
            joinedload(TestResult.tester),
            joinedload(TestResult.reviewer),
            joinedload(TestResult.threshold_config),
            joinedload(TestResult.sample),
        )
        .filter_by(id=result_id)
        .first_or_404()
    )
    if not warga_can_view_result(result, g.user.id):
        abort(404)
    history = (
        TestResult.query.join(WaterSource)
        .filter(TestResult.source_id == result.source_id)
        .filter(
            or_(
                and_(
                    WaterSource.status_verifikasi == "terverifikasi",
                    TestResult.review_status.in_(
                        ("tervalidasi_internal", "tidak_perlu_telaah")
                    ),
                ),
                TestResult.sample.has(Sample.diajukan_oleh == g.user.id),
            )
        )
        .order_by(TestResult.created_at.desc(), TestResult.id.desc())
        .limit(10)
        .all()
    )
    visible_history = [
        entry
        for entry in history
        if warga_can_view_result(entry, g.user.id)
    ]
    trend = [
        {
            "id": entry.id,
            "date": (
                entry.tanggal_pengambilan.isoformat()
                if entry.tanggal_pengambilan
                else entry.created_at.isoformat()
            ),
            "ph": entry.ph,
            "tds_mgl": entry.tds_mgl,
            "kekeruhan_ntu": entry.kekeruhan_ntu,
        }
        for entry in reversed(visible_history)
    ]
    return render_template(
        "warga/hasil_detail.html",
        result=result,
        result_context=result_parameter_context(result),
        review_status_labels=REVIEW_STATUS_LABELS,
        trend=trend,
        owns_sample=(
            result.sample is not None
            and result.sample.diajukan_oleh == g.user.id
        ),
    )


@warga_bp.get("/sumber/<int:source_id>/riwayat")
@role_required("warga")
def riwayat_sumber(source_id):
    source = db.session.get(WaterSource, source_id)
    if source is None or (
        source.status_verifikasi != "terverifikasi"
        and source.dibuat_oleh != g.user.id
    ):
        abort(404)
    entries = [
        result
        for result in build_source_history(source_id).traverse()
        if warga_can_view_result(result, g.user.id)
    ]
    result_contexts = {
        result.id: result_parameter_context(result) for result in entries
    }
    return render_template(
        "warga/riwayat.html",
        source=source,
        entries=entries,
        potential_impacts=upstream_pollution_impacts().get(source_id, []),
        review_status_labels=REVIEW_STATUS_LABELS,
        result_contexts=result_contexts,
    )
