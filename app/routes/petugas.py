from datetime import date, datetime, time, timedelta

from flask import abort, Blueprint, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app import db
from app.models import LabActivityLog, Sample, TestResult, User, WaterSource, utcnow
from app.routes.auth import role_required
from app.services.antrean import build_sample_queue, process_next_sample
from app.services.diagnosis import (
    MEASUREMENT_FIELDS,
    MEASUREMENT_ORDER,
    build_diagnosis_trail,
    save_result,
)
from app.services.jaringan import trace_downstream
from app.services.lab_activity import record_lab_activity
from app.services.riwayat import (
    build_source_history,
    correct_history_entry,
    delete_history_entry,
)
from app.services.undo import action_label, build_undo_stack, undo_latest_action

petugas_bp = Blueprint("petugas", __name__, url_prefix="/petugas")

REVIEW_STATUS_LABELS = {
    "menunggu_telaah": "Menunggu telaah internal",
    "tervalidasi_internal": "Ditelaah internal",
    "perlu_pemeriksaan_ulang": "Perlu pemeriksaan ulang",
    "tidak_perlu_telaah": "Tidak memerlukan telaah internal",
}
ACTIVITY_TYPE_LABELS = {
    "sampel_diajukan": "Sampel diajukan",
    "pemeriksaan_dimulai": "Pemeriksaan dimulai",
    "hasil_disimpan": "Hasil disimpan",
    "hasil_dikoreksi": "Hasil dikoreksi",
    "hasil_dihapus": "Hasil dihapus",
    "hasil_diurungkan": "Undo hasil",
    "hasil_diteliti": "Telaah internal",
}


@petugas_bp.get("/antrean")
@role_required("petugas_lab", "admin")
def antrean():
    queue = build_sample_queue()
    lanes = queue.display()
    query = request.args.get("q", "").strip()
    priority_samples = lanes["priority"]
    regular_samples = lanes["regular"]
    total = queue.size()
    if query:
        needle = query.lstrip("#").casefold()

        def matches(sample):
            return any(
                needle in value.casefold()
                for value in (
                    str(sample.id),
                    sample.source.nama,
                    sample.source.tipe,
                    sample.submitter.nama if sample.submitter else "",
                )
            )

        priority_samples = [sample for sample in priority_samples if matches(sample)]
        regular_samples = [sample for sample in regular_samples if matches(sample)]
    return render_template(
        "petugas/antrean.html",
        priority_samples=priority_samples,
        regular_samples=regular_samples,
        total=total,
        visible_total=len(priority_samples) + len(regular_samples),
        search_query=query,
    )


@petugas_bp.get("/pemeriksaan")
@role_required("petugas_lab", "admin")
def pemeriksaan():
    active_samples = (
        Sample.query.filter_by(status="diproses", asal="warga")
        .order_by(Sample.created_at.asc(), Sample.id.asc())
        .options(
            joinedload(Sample.source).joinedload(WaterSource.region),
            joinedload(Sample.submitter),
        )
        .all()
    )
    started_by = {}
    started_at = {}
    sample_ids = [sample.id for sample in active_samples]
    if sample_ids:
        starts = (
            LabActivityLog.query.filter(
                LabActivityLog.sample_id.in_(sample_ids),
                LabActivityLog.event_type == "pemeriksaan_dimulai",
            )
            .order_by(LabActivityLog.created_at.desc(), LabActivityLog.id.desc())
            .all()
        )
        for entry in starts:
            if entry.sample_id not in started_by:
                started_by[entry.sample_id] = (
                    entry.actor.nama if entry.actor is not None else "Staf"
                )
                started_at[entry.sample_id] = entry.created_at
    return render_template(
        "petugas/pemeriksaan.html",
        active_samples=active_samples,
        started_by=started_by,
        started_at=started_at,
    )


def _parse_date_filter(name):
    value = request.args.get(name, "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        flash("Format tanggal filter tidak valid.", "error")
        return None


def _page_number():
    try:
        return max(1, int(request.args.get("page", "1")))
    except ValueError:
        flash("Nomor halaman tidak valid.", "error")
        return 1


def _result_filter_redirect():
    filters = {
        key: request.args.get(key)
        for key in ("q", "review_status", "verdict", "from_date", "to_date", "page")
        if request.args.get(key)
    }
    return redirect(url_for("petugas.hasil", **filters))


@petugas_bp.get("/hasil")
@role_required("petugas_lab", "admin")
def hasil():
    query_text = request.args.get("q", "").strip()
    review_status = request.args.get("review_status", "").strip()
    verdict = request.args.get("verdict", "").strip()
    allowed_review_statuses = {
        "menunggu_telaah",
        "tervalidasi_internal",
        "perlu_pemeriksaan_ulang",
        "tidak_perlu_telaah",
    }
    allowed_verdicts = {"BERSIH", "WASPADA", "TIDAK_LAYAK"}
    if review_status and review_status not in allowed_review_statuses:
        flash("Filter status telaah tidak valid.", "error")
        review_status = ""
    if verdict and verdict not in allowed_verdicts:
        flash("Filter hasil screening tidak valid.", "error")
        verdict = ""

    date_from = _parse_date_filter("from_date")
    date_to = _parse_date_filter("to_date")
    if date_from and date_to and date_from > date_to:
        flash("Tanggal awal tidak boleh melewati tanggal akhir.", "error")
        date_from = date_to = None

    results_query = TestResult.query.join(WaterSource).options(
        joinedload(TestResult.source),
        joinedload(TestResult.tester),
        joinedload(TestResult.reviewer),
    )
    if query_text:
        search = f"%{query_text}%"
        search_filters = [
            WaterSource.nama.ilike(search),
            TestResult.referensi.ilike(search),
        ]
        numeric_query = query_text.lstrip("#")
        if numeric_query.isdigit():
            numeric_id = int(numeric_query)
            search_filters.extend(
                [
                    TestResult.id == numeric_id,
                    TestResult.sample_id == numeric_id,
                ]
            )
        results_query = results_query.filter(or_(*search_filters))
    if review_status:
        results_query = results_query.filter(
            TestResult.review_status == review_status
        )
        if review_status == "menunggu_telaah":
            results_query = results_query.filter(TestResult.sumber_data != "publikasi")
    if verdict:
        results_query = results_query.filter(TestResult.vonis == verdict)
    if date_from:
        results_query = results_query.filter(
            TestResult.created_at >= datetime.combine(date_from, time.min)
        )
    if date_to:
        results_query = results_query.filter(
            TestResult.created_at
            < datetime.combine(date_to + timedelta(days=1), time.min)
        )

    total = results_query.count()
    page_size = 20
    page = _page_number()
    last_page = max(1, (total + page_size - 1) // page_size)
    if page > last_page:
        page = last_page
    results = (
        results_query.order_by(TestResult.created_at.desc(), TestResult.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return render_template(
        "petugas/hasil.html",
        results=results,
        total=total,
        page=page,
        last_page=last_page,
        review_status_labels=REVIEW_STATUS_LABELS,
        filters={
            "q": query_text,
            "review_status": review_status,
            "verdict": verdict,
            "from_date": request.args.get("from_date", ""),
            "to_date": request.args.get("to_date", ""),
        },
    )


@petugas_bp.post("/hasil/<int:result_id>/telaah")
@role_required("petugas_lab", "admin")
def telaah_hasil(result_id):
    result = db.session.get(TestResult, result_id)
    if result is None:
        abort(404)
    if result.sumber_data == "publikasi":
        flash(
            "Hasil publikasi tidak menggunakan alur telaah screening internal.",
            "error",
        )
        return _result_filter_redirect()
    if result.diuji_oleh == g.user.id:
        flash("Pemeriksa tidak dapat menelaah hasilnya sendiri.", "error")
        return _result_filter_redirect()

    action = request.form.get("review_status", "")
    note = request.form.get("review_note", "").strip()
    if action not in {"tervalidasi_internal", "perlu_pemeriksaan_ulang"}:
        flash("Pilihan telaah tidak valid.", "error")
        return _result_filter_redirect()
    if len(note) > 1000:
        flash("Catatan telaah maksimal 1.000 karakter.", "error")
        return _result_filter_redirect()
    if action == "perlu_pemeriksaan_ulang" and not note:
        flash("Catatan diperlukan untuk meminta pemeriksaan ulang.", "error")
        return _result_filter_redirect()

    result.review_status = action
    result.reviewed_by = g.user.id
    result.reviewed_at = utcnow()
    result.review_note = note or None
    label = (
        "ditelaah internal"
        if action == "tervalidasi_internal"
        else "diminta pemeriksaan ulang"
    )
    record_lab_activity(
        "hasil_diteliti",
        f"Hasil #{result.id} {label} oleh {g.user.nama}."
        + (f" Catatan: {note}" if note else ""),
        actor_id=g.user.id,
        sample_id=result.sample_id,
        test_result_id=result.id,
    )
    db.session.commit()
    if result.sample is not None and result.sample.diajukan_oleh is not None:
        from app.services.notifikasi import notify_users

        review_message = (
            "Hasil pemeriksaan telah ditelaah internal."
            if action == "tervalidasi_internal"
            else f"Hasil memerlukan pemeriksaan ulang. Catatan petugas: {note}"
        )
        notify_users(
            [result.sample.diajukan_oleh],
            "lab_result_reviewed",
            (
                f"Hasil sampel #{result.sample_id} "
                f"{'telah divalidasi' if action == 'tervalidasi_internal' else 'memerlukan pemeriksaan ulang'}"
            ),
            review_message,
        )
    if action == "perlu_pemeriksaan_ulang":
        from app.services.notifikasi import notify_roles

        notify_roles(
            ("admin", "petugas_lab"),
            "lab_result_recheck",
            f"Hasil sampel #{result.sample_id or result.id} perlu diperiksa ulang",
            note,
        )
        flash("Hasil ditandai perlu pemeriksaan ulang.", "success")
    else:
        flash("Telaah internal hasil berhasil disimpan.", "success")
    return _result_filter_redirect()


@petugas_bp.get("/riwayat-pemeriksaan")
@role_required("petugas_lab", "admin")
def riwayat_pemeriksaan():
    query_text = request.args.get("q", "").strip()
    event_type = request.args.get("event_type", "").strip()
    allowed_event_types = {
        "sampel_diajukan",
        "pemeriksaan_dimulai",
        "hasil_disimpan",
        "hasil_dikoreksi",
        "hasil_dihapus",
        "hasil_diurungkan",
        "hasil_diteliti",
    }
    if event_type and event_type not in allowed_event_types:
        flash("Filter aktivitas tidak valid.", "error")
        event_type = ""
    date_from = _parse_date_filter("from_date")
    date_to = _parse_date_filter("to_date")
    if date_from and date_to and date_from > date_to:
        flash("Tanggal awal tidak boleh melewati tanggal akhir.", "error")
        date_from = date_to = None

    activity_query = LabActivityLog.query.outerjoin(
        User, LabActivityLog.actor_id == User.id
    )
    if query_text:
        search = f"%{query_text}%"
        filters = [LabActivityLog.summary.ilike(search), User.nama.ilike(search)]
        if query_text.lstrip("#").isdigit():
            filters.append(
                LabActivityLog.sample_id == int(query_text.lstrip("#"))
            )
        activity_query = activity_query.filter(or_(*filters))
    if event_type:
        activity_query = activity_query.filter(
            LabActivityLog.event_type == event_type
        )
    if date_from:
        activity_query = activity_query.filter(
            LabActivityLog.created_at >= datetime.combine(date_from, time.min)
        )
    if date_to:
        activity_query = activity_query.filter(
            LabActivityLog.created_at
            < datetime.combine(date_to + timedelta(days=1), time.min)
        )

    total = activity_query.count()
    page_size = 25
    page = _page_number()
    last_page = max(1, (total + page_size - 1) // page_size)
    if page > last_page:
        page = last_page
    entries = (
        activity_query.order_by(
            LabActivityLog.created_at.desc(), LabActivityLog.id.desc()
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return render_template(
        "petugas/riwayat_pemeriksaan.html",
        entries=entries,
        total=total,
        page=page,
        last_page=last_page,
        activity_type_labels=ACTIVITY_TYPE_LABELS,
        filters={
            "q": query_text,
            "event_type": event_type,
            "from_date": request.args.get("from_date", ""),
            "to_date": request.args.get("to_date", ""),
        },
    )


@petugas_bp.post("/antrean/proses-next")
@role_required("petugas_lab", "admin")
def proses_next():
    sample = process_next_sample(g.user.id)
    if sample is None:
        flash("Tidak ada sampel yang menunggu.", "info")
        return redirect(url_for("petugas.antrean"))
    flash(f"Sampel #{sample.id} diambil untuk diproses.", "success")
    return redirect(url_for("petugas.diagnosis", sample_id=sample.id))


@petugas_bp.route("/diagnosis/<int:sample_id>", methods=["GET", "POST"])
@role_required("petugas_lab", "admin")
def diagnosis(sample_id):
    sample = Sample.query.filter_by(id=sample_id, status="diproses").first_or_404()
    key = f"diagnosis:{sample.id}"
    measurements = session.get(key, {})
    trail = build_diagnosis_trail(measurements)
    step = next(
        (field for field in MEASUREMENT_ORDER if field not in measurements), "review"
    )
    if request.method == "POST":
        action = request.form.get("action", "next")
        if action == "back":
            last = trail.pop() if not trail.is_empty() else None
            if last:
                measurements.pop(last["field"], None)
                session[key] = measurements
            return redirect(url_for("petugas.diagnosis", sample_id=sample.id))
        if action == "save":
            if step != "review":
                flash("Lengkapi semua pengukuran sebelum menyimpan hasil.", "error")
                return redirect(url_for("petugas.diagnosis", sample_id=sample.id))
            try:
                result = save_result(sample.id, g.user.id, measurements)
            except ValueError as error:
                flash(str(error), "error")
                return redirect(url_for("petugas.diagnosis", sample_id=sample.id))
            session.pop(key, None)
            flash(f"Hasil sampel #{sample.id} tersimpan: {result.vonis}.", "success")
            return redirect(url_for("petugas.hasil"))

        field = request.form.get("field")
        if field != step or field not in MEASUREMENT_FIELDS:
            flash("Langkah diagnosis tidak sesuai.", "error")
            return redirect(url_for("petugas.diagnosis", sample_id=sample.id))
        try:
            value = float(request.form.get("value", ""))
            if not (MEASUREMENT_FIELDS[field]["minimum"] <= value <= MEASUREMENT_FIELDS[field]["maximum"]):
                raise ValueError
            if value != value or value in (float("inf"), float("-inf")):
                raise ValueError
        except (TypeError, ValueError):
            flash(
                f"Nilai {MEASUREMENT_FIELDS[field]['label']} harus berupa angka dalam rentang fisik.",
                "error",
            )
            return redirect(url_for("petugas.diagnosis", sample_id=sample.id))
        measurements[field] = value
        session[key] = measurements
        return redirect(url_for("petugas.diagnosis", sample_id=sample.id))

    verdict = None
    trace = []
    if step == "review":
        from app.services.diagnosis import evaluate_measurements

        verdict, trace = evaluate_measurements(measurements)
    return render_template(
        "petugas/diagnosis.html",
        sample=sample,
        step=step,
        field=MEASUREMENT_FIELDS.get(step),
        field_name=step,
        measurements=measurements,
        trail=trail.to_list(),
        verdict=verdict,
        trace=trace,
    )


@petugas_bp.get("/riwayat-entri")
@role_required("petugas_lab", "admin")
def riwayat_entri():
    stack = build_undo_stack(g.user.id)
    return render_template(
        "petugas/undo.html",
        actions=stack.to_list(),
        action_label=action_label,
    )


@petugas_bp.post("/riwayat-entri/undo")
@role_required("petugas_lab", "admin")
def undo_entri():
    try:
        outcome = undo_latest_action(g.user.id)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("petugas.riwayat_entri"))
    if outcome is None:
        flash("Belum ada entri yang dapat diurungkan.", "info")
        return redirect(url_for("petugas.riwayat_entri"))
    if outcome.action == "simpan_hasil":
        message = (
            f"Hasil sampel #{outcome.sample_id} diurungkan; sampel kembali menunggu."
        )
    elif outcome.action == "koreksi_hasil":
        message = (
            f"Koreksi entri #{outcome.result_id} diurungkan; nilai diagnosis dan "
            "status sumber dipulihkan."
        )
    else:
        message = (
            f"Penghapusan entri #{outcome.result_id} diurungkan; hasil dan status "
            "sampel/sumber dipulihkan."
        )
    flash(message, "success")
    return redirect(url_for("petugas.riwayat_entri"))


@petugas_bp.get("/sumber/<int:source_id>/riwayat")
@role_required("petugas_lab", "admin")
def riwayat_sumber(source_id):
    source = db.session.get(WaterSource, source_id)
    if source is None:
        abort(404)
    history = build_source_history(source_id)
    return render_template(
        "petugas/riwayat.html",
        source=source,
        source_id=source_id,
        entries=history.traverse(),
        review_status_labels=REVIEW_STATUS_LABELS,
    )


@petugas_bp.post("/sumber/<int:source_id>/riwayat/<int:result_id>/hapus")
@role_required("petugas_lab", "admin")
def hapus_riwayat(source_id, result_id):
    try:
        result = delete_history_entry(source_id, result_id, g.user.id)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("petugas.riwayat_sumber", source_id=source_id))
    if result is None:
        abort(404)
    flash(f"Entri #{result.id} dihapus; sampel kembali menunggu.", "success")
    return redirect(url_for("petugas.riwayat_sumber", source_id=source_id))


@petugas_bp.post("/sumber/<int:source_id>/riwayat/<int:result_id>/koreksi")
@role_required("petugas_lab", "admin")
def koreksi_riwayat(source_id, result_id):
    measurements = {
        "ph": request.form.get("ph"),
        "kekeruhan_ntu": request.form.get("kekeruhan_ntu"),
        "tds_mgl": request.form.get("tds_mgl"),
        "sisa_klorin_mgl": request.form.get("sisa_klorin_mgl"),
    }
    try:
        result = correct_history_entry(source_id, result_id, measurements, g.user.id)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("petugas.riwayat_sumber", source_id=source_id))
    if result is None:
        abort(404)
    flash(f"Entri #{result.id} berhasil dikoreksi: {result.vonis}.", "success")
    return redirect(url_for("petugas.riwayat_sumber", source_id=source_id))


@petugas_bp.route("/lacak-dampak", methods=["GET", "POST"])
@role_required("petugas_lab", "admin")
def lacak_dampak():
    from app.services.jaringan import network_snapshot

    sources, edges = network_snapshot()
    impacted = []
    selected_source_id = None
    if request.method == "POST":
        try:
            selected_source_id = int(request.form.get("source_id", ""))
            impacted = trace_downstream(selected_source_id)
        except (ValueError, LookupError) as error:
            flash(str(error), "error")
            selected_source_id = None
    return render_template(
        "petugas/lacak_dampak.html",
        sources=sources,
        edges=edges,
        impacted=impacted,
        selected_source_id=selected_source_id,
    )
