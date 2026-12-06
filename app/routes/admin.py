import math
import csv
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

from app import db
from app.data_migrations import ensure_admin_schema
from app.models import (
    DiagnosisThresholdConfig,
    IotDevice,
    Region,
    RiverEdge,
    Sample,
    SensorReading,
    TestResult,
    User,
    WaterSource,
)
from app.routes.auth import role_required
from app.services.jaringan import add_river_edge, network_snapshot, remove_river_edge
from app.services.diagnosis import (
    diagnosis_threshold_presets,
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
SOURCE_VERIFICATION_STATUSES = {
    "menunggu": "Menunggu verifikasi",
    "terverifikasi": "Terverifikasi",
    "ditolak": "Ditolak",
}


@admin_bp.get("/pengguna")
@role_required("admin")
def pengguna():
    users = User.query.order_by(User.role, User.nama, User.id).all()
    return render_template("admin/pengguna.html", users=users)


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
        active_admins = User.query.filter_by(role="admin", aktif=True).count()
        if active_admins <= 1:
            flash("Akun admin aktif terakhir tidak dapat dinonaktifkan atau diturunkan.", "error")
            return redirect(url_for("admin.pengguna"))
    user.role = role
    user.aktif = aktif
    db.session.commit()
    flash(f"Hak akses {user.nama} berhasil diperbarui.", "success")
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
    for key, value in values.items():
        setattr(region, key, value)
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
    db.session.delete(region)
    db.session.commit()
    flash(f"Wilayah {nama} berhasil dihapus.", "success")
    return redirect(url_for("admin.wilayah"))


def _source_values(form):
    nama = form.get("nama", "").strip()
    tipe = form.get("tipe", "")
    status = form.get("status_terakhir", "")
    raw_region_id = form.get("region_id", "").strip()
    raw_lat = form.get("lat", "").strip()
    raw_lng = form.get("lng", "").strip()
    if not nama or len(nama) > 160:
        raise ValueError("Nama sumber wajib diisi (maksimal 160 karakter).")
    if tipe not in SOURCE_TYPES:
        raise ValueError("Jenis sumber tidak valid.")
    if status not in SOURCE_STATUSES:
        raise ValueError("Status sumber tidak valid.")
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
    }


def _source_page():
    try:
        results = search_water_sources(request.args)
    except ValueError as error:
        flash(str(error), "error")
        results = []
    return render_template(
        "admin/sumber_air.html",
        sources=[result.source for result in results],
        regions=region_filter_options(),
        source_types=sorted(SOURCE_TYPES),
        source_statuses=sorted(SOURCE_STATUSES),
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
        values = _source_values(request.form)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("admin.sumber_air"))
    for key, value in values.items():
        setattr(source, key, value)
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
    db.session.delete(source)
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
    source.status_verifikasi = status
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
        results = search_water_sources(request.args)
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
        config = DiagnosisThresholdConfig(
            **values,
            updated_by=g.user.id,
            catatan=catatan,
        )
        db.session.add(config)
        db.session.flush()
        synchronize_master_parameters(get_active_thresholds())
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


@admin_bp.route("/jaringan", methods=["GET", "POST"])
@role_required("admin")
def jaringan():
    if request.method == "POST":
        try:
            source_id = int(request.form.get("dari_source_id", ""))
            target_id = int(request.form.get("ke_source_id", ""))
            distance = request.form.get("jarak_km", "")
            edge = add_river_edge(source_id, target_id, distance)
        except (ValueError, TypeError) as error:
            flash(str(error), "error")
        else:
            flash(f"Edge #{edge.id} berhasil ditambahkan.", "success")
        return redirect(url_for("admin.jaringan"))
    sources, edges = network_snapshot()
    return render_template("admin/jaringan.html", sources=sources, edges=edges)


@admin_bp.post("/jaringan/<int:edge_id>/hapus")
@role_required("admin")
def hapus_edge(edge_id):
    edge = remove_river_edge(edge_id)
    if edge is None:
        abort(404)
    flash(f"Edge #{edge.id} berhasil dihapus.", "success")
    return redirect(url_for("admin.jaringan"))
