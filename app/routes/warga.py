from flask import abort, Blueprint, flash, g, redirect, render_template, request, url_for

from app import db
from app.models import Region, Sample, WaterSource
from app.routes.auth import role_required
from app.services.antrean import queue_position, submit_sample
from app.services.jaringan import upstream_pollution_impacts
from app.services.pencarian import region_filter_options, search_water_sources
from app.services.riwayat import build_source_history
from app.services.sumber import find_duplicate_source
from app.services.uploads import remove_source_photo, store_source_photo

warga_bp = Blueprint("warga", __name__, url_prefix="/warga")


@warga_bp.route("/sumber/baru", methods=["GET", "POST"])
@role_required("warga")
def sumber_baru():
    if request.method == "POST":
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
            )
            db.session.add(sample)
            db.session.commit()
        except Exception:
            db.session.rollback()
            remove_source_photo(foto_path)
            raise
        flash(
            f"Sumber air berhasil dilaporkan; sampel #{sample.id} masuk antrean.",
            "success",
        )
        return redirect(url_for("warga.dashboard"))

    return render_template(
        "warga/sumber_baru.html", regions=Region.query.order_by(Region.nama).all()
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
    return render_template(
        "warga/dashboard.html",
        sources=sources,
        samples=samples,
        source_count=len(sources),
        waiting_count=sum(sample.status == "menunggu" for sample in samples),
        processing_count=sum(sample.status == "diproses" for sample in samples),
        completed_count=sum(sample.status == "selesai" for sample in samples),
    )


@warga_bp.get("/cari-sumber")
@role_required("warga")
def cari_sumber():
    try:
        results = search_water_sources(
            request.args, verified_only=True, owner_id=g.user.id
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
    )


@warga_bp.route("/sampel/baru", methods=["GET", "POST"])
@role_required("warga")
def sampel_baru():
    sources = WaterSource.query.filter_by(dibuat_oleh=g.user.id).order_by(WaterSource.id).all()
    if request.method == "POST":
        try:
            source_id = int(request.form.get("source_id", ""))
        except ValueError:
            flash("Pilih sumber air yang valid.", "error")
            return redirect(url_for("warga.sampel_baru"))
        source = WaterSource.query.filter_by(
            id=source_id, dibuat_oleh=g.user.id
        ).first()
        if source is None:
            flash("Sumber air tidak ditemukan pada akun Anda.", "error")
            return redirect(url_for("warga.sampel_baru"))
        sample = submit_sample(
            source.id,
            g.user.id,
            priority=request.form.get("prioritas") == "yes",
        )
        flash(f"Sampel #{sample.id} masuk antrean.", "success")
        return redirect(url_for("warga.sampel_detail", sample_id=sample.id))
    return render_template("warga/sampel_baru.html", sources=sources)


@warga_bp.get("/sampel/<int:sample_id>")
@role_required("warga")
def sampel_detail(sample_id):
    sample = Sample.query.filter_by(
        id=sample_id, diajukan_oleh=g.user.id
    ).first_or_404()
    return render_template(
        "warga/sampel_detail.html",
        sample=sample,
        position=queue_position(sample.id),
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
    return render_template(
        "warga/riwayat.html",
        source=source,
        entries=build_source_history(source_id).traverse(),
        potential_impacts=upstream_pollution_impacts().get(source_id, []),
    )
