import math
import csv
import json
from io import BytesIO, StringIO

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from openpyxl import Workbook
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app import db
from app.data_migrations import ensure_admin_schema
from app.models import (
    DiagnosisThresholdConfig,
    IotAuditLog,
    IotDevice,
    LabActivityLog,
    NotificationLog,
    Region,
    RiverEdge,
    Sample,
    SensorReading,
    SystemAuditLog,
    TestResult,
    User,
    WaterSource,
)
from app.routes.auth import role_required
from app.services.jaringan import add_river_edge, network_snapshot, remove_river_edge
from app.services.diagnosis import (
    diagnosis_threshold_presets,
    evaluate_measurements,
    get_active_thresholds,
    synchronize_master_parameters,
)
from app.services.ika import calculate_ika
from app.services.pencarian import region_filter_options, search_water_sources

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
ROLES = {"warga", "petugas_lab", "admin"}
REGION_LEVELS = ("provinsi", "kabupaten", "kota", "kecamatan", "desa")
REGION_CHILDREN = {
    "provinsi": {"kabupaten", "kota"},
    "kabupaten": {"kecamatan"},
    "kota": {"kecamatan"},
    "kecamatan": {"desa"},
    "desa": set(),
}
SOURCE_TYPES = {"sumur", "sungai", "pdam", "mata_air"}
SOURCE_STATUSES = {"belum_diuji", "BERSIH", "WASPADA", "TIDAK_LAYAK"}
SOURCE_DATA_TYPES = {"osm", "publikasi", "resmi", "laporan", "simulasi"}
SOURCE_VERIFICATION_STATUSES = {
    "menunggu": "Menunggu verifikasi",
    "terverifikasi": "Terverifikasi",
    "ditolak": "Ditolak",
}


def _record_admin_audit(action, entity_type, entity_id, summary, before=None, after=None):
    db.session.add(
        SystemAuditLog(
            actor_id=g.user.id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            summary=summary,
            before_json=(
                json.dumps(before, ensure_ascii=False, sort_keys=True)
                if before is not None
                else None
            ),
            after_json=(
                json.dumps(after, ensure_ascii=False, sort_keys=True)
                if after is not None
                else None
            ),
        )
    )


def _audit_snapshot(record, fields):
    return {field: getattr(record, field) for field in fields}


@admin_bp.get("/pengguna")
@role_required("admin")
def pengguna():
    users = User.query.order_by(User.role, User.nama, User.id).all()
    return render_template("admin/pengguna.html", users=users)


@admin_bp.get("/audit")
@role_required("admin")
def audit():
    events = []
    system_logs = (
        SystemAuditLog.query.options(joinedload(SystemAuditLog.actor))
        .order_by(SystemAuditLog.created_at.desc(), SystemAuditLog.id.desc())
        .limit(100)
        .all()
    )
    for entry in system_logs:
        events.append(
            {
                "created_at": entry.created_at,
                "actor": entry.actor.nama if entry.actor else "Akun tidak tersedia",
                "category": "Perubahan administrasi",
                "summary": entry.summary,
                "entity": f"{entry.entity_type} · {entry.entity_id or '—'}",
                "before": json.loads(entry.before_json) if entry.before_json else None,
                "after": json.loads(entry.after_json) if entry.after_json else None,
                "metadata": None,
                "sort_id": entry.id,
            }
        )

    lab_logs = (
        LabActivityLog.query.options(
            joinedload(LabActivityLog.actor),
            joinedload(LabActivityLog.sample),
        )
        .order_by(LabActivityLog.created_at.desc(), LabActivityLog.id.desc())
        .limit(100)
        .all()
    )
    for entry in lab_logs:
        events.append(
            {
                "created_at": entry.created_at,
                "actor": entry.actor.nama if entry.actor else "Akun tidak tersedia",
                "category": "Aktivitas laboratorium",
                "summary": entry.summary,
                "entity": (
                    f"Sampel · {entry.sample_id}"
                    if entry.sample_id is not None
                    else "Aktivitas pemeriksaan"
                ),
                "before": None,
                "after": None,
                "metadata": None,
                "sort_id": entry.id,
            }
        )

    iot_logs = (
        IotAuditLog.query.order_by(
            IotAuditLog.created_at.desc(), IotAuditLog.id.desc()
        )
        .limit(100)
        .all()
    )
    for entry in iot_logs:
        events.append(
            {
                "created_at": entry.created_at,
                "actor": "Perangkat / sistem",
                "category": "Keamanan IoT",
                "summary": entry.detail or entry.event_type.replace("_", " "),
                "entity": entry.device_identifier or "Perangkat tidak diketahui",
                "before": None,
                "after": None,
                "metadata": f"IP {entry.ip_address}" if entry.ip_address else None,
                "sort_id": entry.id,
            }
        )

    events.sort(key=lambda event: (event["created_at"], event["sort_id"]), reverse=True)
    return render_template("admin/audit.html", events=events[:100])


@admin_bp.post("/pengguna/<int:user_id>")
@role_required("admin")
def perbarui_pengguna(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    role = request.form.get("role", "")
    aktif = request.form.get("aktif") == "true"
    if role not in ROLES:
        flash("Role pengguna tidak valid.", "error")
        return redirect(url_for("admin.pengguna"))
    if user.id == g.user.id and (role != user.role or not aktif):
        flash("Anda tidak dapat menurunkan role atau menonaktifkan akun sendiri.", "error")
        return redirect(url_for("admin.pengguna"))
    if user.role == "admin" and user.aktif and (
        role != "admin" or not aktif
    ):
        active_admins = (
            User.query.filter_by(role="admin", aktif=True)
            .order_by(User.id)
            .with_for_update()
            .all()
        )
        if len(active_admins) <= 1:
            flash("Akun admin aktif terakhir tidak dapat dinonaktifkan atau diturunkan.", "error")
            return redirect(url_for("admin.pengguna"))
    before = _audit_snapshot(user, ("role", "aktif"))
    user.role = role
    user.aktif = aktif
    after = _audit_snapshot(user, ("role", "aktif"))
    if before != after:
        _record_admin_audit(
            "perbarui",
            "pengguna",
            user.id,
            f"Hak akses {user.nama} diperbarui.",
            before,
            after,
        )
    db.session.commit()
    flash(f"Hak akses {user.nama} berhasil diperbarui.", "success")
    return redirect(url_for("admin.pengguna"))


@admin_bp.post("/pengguna/<int:user_id>/hapus")
@role_required("admin")
def hapus_pengguna(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == g.user.id:
        flash("Akun yang sedang digunakan tidak dapat dihapus.", "error")
        return redirect(url_for("admin.pengguna"))
    if user.role == "admin" and user.aktif:
        active_admins = (
            User.query.filter_by(role="admin", aktif=True)
            .order_by(User.id)
            .with_for_update()
            .all()
        )
        if len(active_admins) <= 1:
            flash(
                "Admin aktif terakhir tidak dapat dihapus. Tambahkan atau aktifkan admin lain terlebih dahulu.",
                "error",
            )
            return redirect(url_for("admin.pengguna"))

    user_id = user.id
    role = user.role
    before = _audit_snapshot(user, ("role", "aktif"))
    db.session.delete(user)
    _record_admin_audit(
        "hapus",
        "pengguna",
        user_id,
        f"Akun pengguna #{user_id} ({role}) dihapus.",
        before=before,
    )
    db.session.commit()
    flash(
        "Akun berhasil dihapus. Data sumber, sampel, dan catatan aktivitas terkait tetap disimpan.",
        "success",
    )
    return redirect(url_for("admin.pengguna"))


def _region_values(form, current=None):
    nama = form.get("nama", "").strip()
    level = form.get("level", "")
    raw_parent_id = form.get("parent_id", "").strip()
    if not nama or len(nama) > 120:
        raise ValueError("Nama wilayah wajib diisi (maksimal 120 karakter).")
    if level not in REGION_LEVELS:
        raise ValueError("Tingkat wilayah tidak valid.")
    try:
        parent_id = int(raw_parent_id) if raw_parent_id else None
    except ValueError as error:
        raise ValueError("Induk wilayah tidak valid.") from error

    parent = db.session.get(Region, parent_id) if parent_id is not None else None
    if parent_id is not None and parent is None:
        raise ValueError("Induk wilayah tidak ditemukan.")
    if parent is None:
        if level != "provinsi":
            raise ValueError("Wilayah selain provinsi harus memiliki induk.")
    elif level not in REGION_CHILDREN[parent.level]:
        raise ValueError("Tingkat wilayah tidak sesuai dengan induknya.")

    if current is not None:
        if parent_id == current.id:
            raise ValueError("Wilayah tidak dapat menjadi induk bagi dirinya sendiri.")
        ancestor = parent
        while ancestor is not None:
            if ancestor.id == current.id:
                raise ValueError("Perubahan ini akan membentuk siklus hierarki.")
            ancestor = ancestor.parent
        if any(child.level not in REGION_CHILDREN[level] for child in current.children):
            raise ValueError("Tingkat baru tidak sesuai dengan wilayah anak yang ada.")
    return {"nama": nama, "level": level, "parent_id": parent_id}


@admin_bp.route("/wilayah", methods=["GET", "POST"])
@role_required("admin")
def wilayah():
    if request.method == "POST":
        try:
            region = Region(**_region_values(request.form))
            db.session.add(region)
            db.session.flush()
            _record_admin_audit(
                "buat",
                "wilayah",
                region.id,
                f"Wilayah {region.nama} ditambahkan.",
                after=_audit_snapshot(region, ("nama", "level", "parent_id")),
            )
            db.session.commit()
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
        else:
            flash(f"Wilayah {region.nama} berhasil ditambahkan.", "success")
        return redirect(url_for("admin.wilayah"))
    regions = Region.query.order_by(Region.level, Region.nama, Region.id).all()
    return render_template(
        "admin/wilayah.html", regions=regions, levels=REGION_LEVELS
    )


@admin_bp.post("/wilayah/<int:region_id>/ubah")
@role_required("admin")
def ubah_wilayah(region_id):
    region = db.session.get(Region, region_id)
    if region is None:
        abort(404)
    try:
        values = _region_values(request.form, region)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("admin.wilayah"))
    before = _audit_snapshot(region, ("nama", "level", "parent_id"))
    for key, value in values.items():
        setattr(region, key, value)
    after = _audit_snapshot(region, ("nama", "level", "parent_id"))
    if before != after:
        _record_admin_audit(
            "perbarui",
            "wilayah",
            region.id,
            f"Wilayah {region.nama} diperbarui.",
            before,
            after,
        )
    db.session.commit()
    flash(f"Wilayah {region.nama} berhasil diperbarui.", "success")
    return redirect(url_for("admin.wilayah"))


@admin_bp.post("/wilayah/<int:region_id>/hapus")
@role_required("admin")
def hapus_wilayah(region_id):
    region = db.session.get(Region, region_id)
    if region is None:
        abort(404)
    if region.children or region.sources:
        flash("Wilayah yang memiliki anak atau sumber air tidak dapat dihapus.", "error")
        return redirect(url_for("admin.wilayah"))
    nama = region.nama
    before = _audit_snapshot(region, ("nama", "level", "parent_id"))
    db.session.delete(region)
    _record_admin_audit(
        "hapus", "wilayah", region.id, f"Wilayah {nama} dihapus.", before=before
    )
    db.session.commit()
    flash(f"Wilayah {nama} berhasil dihapus.", "success")
    return redirect(url_for("admin.wilayah"))


def _source_values(form, current=None):
    nama = form.get("nama", "").strip()
    tipe = form.get("tipe", "")
    status = form.get("status_terakhir", "")
    sumber_data = form.get(
        "sumber_data", current.sumber_data if current is not None else "laporan"
    ).strip()
    referensi = form.get(
        "referensi", (current.referensi or "") if current is not None else ""
    ).strip()
    raw_region_id = form.get("region_id", "").strip()
    raw_lat = form.get("lat", "").strip()
    raw_lng = form.get("lng", "").strip()
    if not nama or len(nama) > 160:
        raise ValueError("Nama sumber wajib diisi (maksimal 160 karakter).")
    if tipe not in SOURCE_TYPES:
        raise ValueError("Jenis sumber tidak valid.")
    if status not in SOURCE_STATUSES:
        raise ValueError("Status sumber tidak valid.")
    if not sumber_data:
        sumber_data = "laporan"
    if sumber_data not in SOURCE_DATA_TYPES:
        raise ValueError("Asal data sumber tidak valid.")
    if len(referensi) > 2000:
        raise ValueError("Referensi asal data maksimal 2000 karakter.")
    try:
        region_id = int(raw_region_id) if raw_region_id else None
    except ValueError as error:
        raise ValueError("Wilayah sumber tidak valid.") from error
    if region_id is not None and db.session.get(Region, region_id) is None:
        raise ValueError("Wilayah sumber tidak ditemukan.")
    if bool(raw_lat) != bool(raw_lng):
        raise ValueError("Lintang dan bujur harus diisi bersama-sama.")
    try:
        lat = float(raw_lat) if raw_lat else None
        lng = float(raw_lng) if raw_lng else None
    except ValueError as error:
        raise ValueError("Koordinat harus berupa angka yang valid.") from error
    if lat is not None and (
        not math.isfinite(lat)
        or not math.isfinite(lng)
        or not -90 <= lat <= 90
        or not -180 <= lng <= 180
    ):
        raise ValueError("Koordinat berada di luar rentang yang valid.")
    return {
        "nama": nama,
        "tipe": tipe,
        "region_id": region_id,
        "lat": lat,
        "lng": lng,
        "status_terakhir": status,
        "sumber_data": sumber_data,
        "referensi": referensi or None,
    }


def _source_page():
    try:
        results = search_water_sources(request.args, exclude_osm=True)
    except ValueError as error:
        flash(str(error), "error")
        results = []
    return render_template(
        "admin/sumber_air.html",
        sources=[result.source for result in results],
        regions=region_filter_options(),
        source_types=sorted(SOURCE_TYPES),
        source_statuses=sorted(SOURCE_STATUSES),
        source_data_types=sorted(SOURCE_DATA_TYPES),
        source_verification_statuses=SOURCE_VERIFICATION_STATUSES.items(),
        search_filters=request.args,
        export_args=request.args.to_dict(flat=True),
    )


@admin_bp.route("/sumber-air", methods=["GET", "POST"])
@role_required("admin")
def sumber_air():
    if request.method == "POST":
        try:
            source = WaterSource(
                **_source_values(request.form),
                dibuat_oleh=g.user.id,
            )
            db.session.add(source)
            db.session.flush()
            _record_admin_audit(
                "buat",
                "sumber_air",
                source.id,
                f"Sumber air {source.nama} ditambahkan.",
                after=_audit_snapshot(
                    source,
                    (
                        "nama",
                        "tipe",
                        "region_id",
                        "lat",
                        "lng",
                        "status_terakhir",
                        "status_verifikasi",
                        "sumber_data",
                        "referensi",
                    ),
                ),
            )
            db.session.commit()
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
        else:
            flash(f"Sumber {source.nama} berhasil ditambahkan.", "success")
        return redirect(url_for("admin.sumber_air"))
    return _source_page()


@admin_bp.post("/sumber-air/<int:source_id>/ubah")
@role_required("admin")
def ubah_sumber_air(source_id):
    source = db.session.get(WaterSource, source_id)
    if source is None:
        abort(404)
    try:
        values = _source_values(request.form, source)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("admin.sumber_air"))
    fields = (
        "nama",
        "tipe",
        "region_id",
        "lat",
        "lng",
        "status_terakhir",
        "status_verifikasi",
        "sumber_data",
        "referensi",
    )
    before = _audit_snapshot(source, fields)
    for key, value in values.items():
        setattr(source, key, value)
    after = _audit_snapshot(source, fields)
    if before != after:
        _record_admin_audit(
            "perbarui",
            "sumber_air",
            source.id,
            f"Data sumber air {source.nama} diperbarui.",
            before,
            after,
        )
    db.session.commit()
    flash(f"Sumber {source.nama} berhasil diperbarui.", "success")
    return redirect(url_for("admin.sumber_air"))


@admin_bp.post("/sumber-air/<int:source_id>/hapus")
@role_required("admin")
def hapus_sumber_air(source_id):
    source = db.session.get(WaterSource, source_id)
    if source is None:
        abort(404)
    has_dependencies = any(
        query.first() is not None
        for query in (
            Sample.query.filter_by(source_id=source_id),
            TestResult.query.filter_by(source_id=source_id),
            RiverEdge.query.filter(
                or_(
                    RiverEdge.dari_source_id == source_id,
                    RiverEdge.ke_source_id == source_id,
                )
            ),
            IotDevice.query.filter_by(source_id=source_id),
            SensorReading.query.filter_by(source_id=source_id),
        )
    )
    if has_dependencies:
        flash("Sumber yang memiliki sampel, hasil, jaringan, atau data historis terkait tidak dapat dihapus.", "error")
        return redirect(url_for("admin.sumber_air"))
    nama = source.nama
    before = _audit_snapshot(
        source,
        (
            "nama",
            "tipe",
            "region_id",
            "lat",
            "lng",
            "status_terakhir",
            "status_verifikasi",
            "sumber_data",
            "referensi",
        ),
    )
    db.session.delete(source)
    _record_admin_audit(
        "hapus", "sumber_air", source.id, f"Sumber air {nama} dihapus.", before=before
    )
    db.session.commit()
    flash(f"Sumber {nama} berhasil dihapus.", "success")
    return redirect(url_for("admin.sumber_air"))


@admin_bp.post("/sumber-air/<int:source_id>/verifikasi")
@role_required("admin")
def verifikasi_sumber_air(source_id):
    source = db.session.get(WaterSource, source_id)
    if source is None:
        abort(404)
    actions = {
        "verifikasi": "terverifikasi",
        "tolak": "ditolak",
    }
    status = actions.get(request.form.get("aksi", ""))
    if status is None:
        flash("Aksi verifikasi sumber tidak valid.", "error")
        return redirect(url_for("admin.sumber_air"))
    before = {"status_verifikasi": source.status_verifikasi}
    source.status_verifikasi = status
    _record_admin_audit(
        "verifikasi",
        "sumber_air",
        source.id,
        f"Status verifikasi sumber {source.nama} diubah menjadi {status}.",
        before,
        {"status_verifikasi": status},
    )
    db.session.commit()
    label = SOURCE_VERIFICATION_STATUSES[status]
    flash(f"Sumber {source.nama} kini berstatus {label.lower()}.", "success")
    return redirect(url_for("admin.sumber_air"))


EXPORT_HEADERS = [
    "ID sumber",
    "Nama sumber",
    "Jenis sumber",
    "Wilayah",
    "Lintang",
    "Bujur",
    "Status kualitas",
    "Waktu uji terakhir",
    "pH",
    "TDS (mg/L)",
    "Kekeruhan (NTU)",
    "Sisa klorin (mg/L)",
    "Skor IKA AquaTrace",
    "Kategori IKA",
    "Alasan diagnosis",
    "Petugas penguji",
]


def _safe_spreadsheet_text(value):
    text = "" if value is None else str(value)
    if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _export_rows():
    try:
        results = search_water_sources(request.args, exclude_osm=True)
    except ValueError as error:
        abort(422, description=str(error))
    rows = []
    for item in results:
        result = item.latest_result
        ika = (
            calculate_ika(result.ph, result.tds_mgl, result.kekeruhan_ntu)
            if result and result.kekeruhan_ntu is not None
            else None
        )
        rows.append(
            [
                item.source.id,
                _safe_spreadsheet_text(item.source.nama),
                _safe_spreadsheet_text(item.source.tipe),
                _safe_spreadsheet_text(
                    item.source.region.nama if item.source.region else None
                ),
                item.source.lat,
                item.source.lng,
                _safe_spreadsheet_text(item.status),
                result.created_at.isoformat(sep=" ") if result else None,
                result.ph if result else None,
                result.tds_mgl if result else None,
                result.kekeruhan_ntu if result else None,
                result.sisa_klorin_mgl if result else None,
                ika["score"] if ika else None,
                ika["category"] if ika else None,
                _safe_spreadsheet_text(result.jejak_keputusan if result else None),
                _safe_spreadsheet_text(
                    result.tester.nama if result and result.tester else None
                ),
            ]
        )
    return rows


@admin_bp.get("/ekspor/sumber-air.csv")
@role_required("admin")
def ekspor_sumber_csv():
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(EXPORT_HEADERS)
    writer.writerows(_export_rows())
    return send_file(
        BytesIO(("\ufeff" + output.getvalue()).encode("utf-8")),
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name="aquatrace-rekap-kualitas-air.csv",
    )


@admin_bp.get("/ekspor/sumber-air.xlsx")
@role_required("admin")
def ekspor_sumber_xlsx():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Kualitas air"
    sheet.append(EXPORT_HEADERS)
    for row in _export_rows():
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        as_attachment=True,
        download_name="aquatrace-rekap-kualitas-air.xlsx",
    )


@admin_bp.route("/diagnosis", methods=["GET", "POST"])
@role_required("admin")
def diagnosis():
    ensure_admin_schema()
    if request.method == "POST":
        try:
            values = {
                field: float(request.form.get(field, ""))
                for field in (
                    "ph_min",
                    "ph_max",
                    "kekeruhan_max_ntu",
                    "tds_max_mgl",
                    "sisa_klorin_min_mgl",
                    "sisa_klorin_max_mgl",
                )
            }
        except (TypeError, ValueError):
            flash("Semua parameter harus berupa angka.", "error")
            return redirect(url_for("admin.diagnosis"))
        if (
            not all(math.isfinite(value) for value in values.values())
            or not 0 <= values["ph_min"] <= values["ph_max"] <= 14
            or not 0 <= values["kekeruhan_max_ntu"] <= 1000
            or not 0 <= values["tds_max_mgl"] <= 5000
            or not 0 <= values["sisa_klorin_min_mgl"]
            <= values["sisa_klorin_max_mgl"]
            <= 5
        ):
            flash("Parameter berada di luar rentang fisik atau pH minimum melebihi maksimum.", "error")
            return redirect(url_for("admin.diagnosis"))
        preset_id = request.form.get("preset", "").strip()
        presets = {item["id"]: item for item in diagnosis_threshold_presets()}
        preset = presets.get(preset_id) if preset_id else None
        if preset_id and preset is None:
            flash("Preset screening tidak valid.", "error")
            return redirect(url_for("admin.diagnosis"))
        catatan = request.form.get("catatan", "").strip()
        if preset:
            basis = preset["source"] or "nilai contoh AquaTrace"
            prefix = f"Preset: {preset_id} | Basis: {basis}"
            if preset["turbidity_note"]:
                prefix = f"{prefix}; {preset['turbidity_note']}"
            catatan = f"{prefix}. {catatan}".strip()
        if len(catatan) > 1000:
            flash("Catatan maksimal 1000 karakter.", "error")
            return redirect(url_for("admin.diagnosis"))
        before = get_active_thresholds()
        config = DiagnosisThresholdConfig(
            **values,
            updated_by=g.user.id,
            catatan=catatan,
        )
        db.session.add(config)
        db.session.flush()
        synchronize_master_parameters(get_active_thresholds())
        _record_admin_audit(
            "buat",
            "parameter_diagnosis",
            config.id,
            "Versi parameter diagnosis baru disimpan.",
            before=before,
            after={**values, "catatan": catatan},
        )
        db.session.commit()
        flash("Parameter diagnosis tersimpan sebagai versi baru.", "success")
        return redirect(url_for("admin.diagnosis"))
    history = DiagnosisThresholdConfig.query.order_by(
        DiagnosisThresholdConfig.updated_at.desc(),
        DiagnosisThresholdConfig.id.desc(),
    ).limit(20).all()
    return render_template(
        "admin/diagnosis.html",
        active=get_active_thresholds(),
        history=history,
        presets=diagnosis_threshold_presets(),
    )


@admin_bp.route("/simulasi-iot", methods=["GET", "POST"])
@role_required("admin", "petugas_lab")
def simulasi_iot():
    measurements = None
    verdict = None
    trace = None
    if request.method == "POST":
        measurements = {
            "ph": request.form.get("ph", "").strip(),
            "kekeruhan_ntu": request.form.get("kekeruhan_ntu", "").strip(),
            "tds_mgl": request.form.get("tds_mgl", "").strip(),
            "sisa_klorin_mgl": request.form.get("sisa_klorin_mgl", "").strip(),
        }
        try:
            verdict, trace = evaluate_measurements(measurements)
        except ValueError as error:
            try:
                errors = json.loads(str(error))
            except json.JSONDecodeError:
                errors = {"umum": str(error)}
            for message in errors.values():
                flash(message, "error")
            verdict = None
            trace = None
    return render_template(
        "admin/simulasi_iot.html",
        active=get_active_thresholds(),
        measurements=measurements,
        verdict=verdict,
        trace=trace,
    )


@admin_bp.route("/jaringan", methods=["GET", "POST"])
@role_required("admin")
def jaringan():
    if request.method == "POST":
        try:
            source_id = int(request.form.get("dari_source_id", ""))
            target_id = int(request.form.get("ke_source_id", ""))
            distance = request.form.get("jarak_km", "")
            selected_sources = WaterSource.query.filter(
                WaterSource.id.in_((source_id, target_id))
            ).all()
            if any(source.sumber_data == "osm" for source in selected_sources):
                raise ValueError(
                    "Simpul OSM belum ditampilkan pada jaringan ini."
                )
            edge = add_river_edge(source_id, target_id, distance)
        except (ValueError, TypeError) as error:
            flash(str(error), "error")
        else:
            _record_admin_audit(
                "buat",
                "edge_jaringan",
                edge.id,
                f"Edge jaringan #{edge.id} ditambahkan.",
                after=_audit_snapshot(
                    edge,
                    (
                        "dari_source_id",
                        "ke_source_id",
                        "jarak_km",
                        "sumber_jarak",
                        "terverifikasi",
                    ),
                ),
            )
            db.session.commit()
            flash(f"Edge #{edge.id} berhasil ditambahkan.", "success")
        return redirect(url_for("admin.jaringan"))
    sources, edges = network_snapshot()
    sources = [source for source in sources if source.sumber_data != "osm"]
    source_ids = {source.id for source in sources}
    edges = [
        edge
        for edge in edges
        if edge.dari_source_id in source_ids and edge.ke_source_id in source_ids
    ]
    return render_template("admin/jaringan.html", sources=sources, edges=edges)


@admin_bp.post("/jaringan/<int:edge_id>/hapus")
@role_required("admin")
def hapus_edge(edge_id):
    existing = db.session.get(RiverEdge, edge_id)
    if existing is None:
        abort(404)
    before = _audit_snapshot(
        existing,
        (
            "dari_source_id",
            "ke_source_id",
            "jarak_km",
            "sumber_jarak",
            "terverifikasi",
        ),
    )
    edge = remove_river_edge(edge_id)
    if edge is None:
        abort(404)
    _record_admin_audit(
        "hapus",
        "edge_jaringan",
        edge.id,
        f"Edge jaringan #{edge.id} dihapus.",
        before=before,
    )
    db.session.commit()
    flash(f"Edge #{edge.id} berhasil dihapus.", "success")
    return redirect(url_for("admin.jaringan"))
