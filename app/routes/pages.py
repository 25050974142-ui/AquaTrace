from datetime import date, datetime, time, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app import db
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

from app.models import (
    IotDevice,
    LabActivityLog,
    NotificationLog,
    Region,
    Sample,
    TestResult,
    User,
    WaterSource,
    utcnow,
)
from app.routes.auth import role_required
from app.services.diagnosis import get_active_thresholds
from app.services.hasil import REVIEW_STATUS_LABELS, quality_gauge_percent
from app.services.jaringan import nearest_clean_source, upstream_pollution_impacts
from app.services.ika import build_ika_analytics, calculate_ika
from app.services.pencarian import region_filter_options, search_water_sources
from app.services.wilayah import region_dashboard_data

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename="img/favicon.svg"))


def _workspace_metrics(public_only=False):
    source_query = WaterSource.query.filter_by(
        status_verifikasi="terverifikasi"
    )
    sample_query = Sample.query
    if public_only:
        sample_query = sample_query.join(WaterSource).filter(
            WaterSource.status_verifikasi == "terverifikasi"
        )
    return {
        "sources": source_query.count(),
        "samples": sample_query.filter(Sample.asal == "warga").count(),
        "waiting": sample_query.filter(
            Sample.status == "menunggu", Sample.asal == "warga"
        ).count(),
        "priority_waiting": sample_query.filter(
            Sample.status == "menunggu",
            Sample.prioritas.is_(True),
            Sample.asal == "warga",
        ).count(),
        "processing": sample_query.filter(
            Sample.status == "diproses", Sample.asal == "warga"
        ).count(),
        "completed": sample_query.filter(
            Sample.status == "selesai", Sample.asal == "warga"
        ).count(),
        "review_waiting": TestResult.query.filter_by(
            review_status="menunggu_telaah"
        )
        .filter(TestResult.sumber_data != "publikasi")
        .count(),
    }


def _workspace_overview():
    return {
        "metrics": _workspace_metrics(),
        "recent_samples": Sample.query.filter_by(asal="warga").order_by(
            Sample.created_at.desc(), Sample.id.desc()
        )
        .options(joinedload(Sample.source))
        .limit(5)
        .all(),
        "recent_results": TestResult.query.order_by(
            TestResult.created_at.desc(), TestResult.id.desc()
        )
        .options(
            joinedload(TestResult.source),
            joinedload(TestResult.tester),
            joinedload(TestResult.reviewer),
        )
        .limit(5)
        .all(),
    }


def _admin_dashboard_data():
    active_device_query = IotDevice.query.filter_by(aktif=True)
    last_seen_cutoff = utcnow() - timedelta(minutes=15)
    pending_sources = WaterSource.query.filter_by(
        status_verifikasi="menunggu"
    ).order_by(WaterSource.created_at.desc(), WaterSource.id.desc()).limit(5).all()
    active_samples = (
        Sample.query.filter(Sample.status.in_(("menunggu", "diproses")))
        .options(joinedload(Sample.source))
        .order_by(Sample.created_at.desc(), Sample.id.desc())
        .limit(5)
        .all()
    )
    priority_tasks = [
        {
            "title": f"Verifikasi sumber · {source.nama}",
            "category": "Sumber baru",
            "status": "Menunggu verifikasi",
            "created_at": source.created_at,
            "url": url_for("admin.sumber_air", status_verifikasi="menunggu"),
        }
        for source in pending_sources
    ] + [
        {
            "title": f"Sampel · {sample.source.nama if sample.source else 'Sumber tidak tersedia'}",
            "category": "Pemeriksaan",
            "status": "Sedang diproses" if sample.status == "diproses" else "Menunggu antrean",
            "created_at": sample.created_at,
            "url": url_for("petugas.antrean"),
        }
        for sample in active_samples
    ]
    priority_tasks.sort(key=lambda task: task["created_at"], reverse=True)
    return {
        "admin_stats": {
            "users": User.query.count(),
            "regions": Region.query.count(),
            "sources": WaterSource.query.count(),
            "samples": Sample.query.count(),
            "completed": Sample.query.filter_by(status="selesai").count(),
            "unread_notifications": NotificationLog.query.filter_by(
                is_read=False
            ).count(),
            "active_samples": Sample.query.filter(
                Sample.status.in_(("menunggu", "diproses"))
            ).count(),
            "quality_alerts": WaterSource.query.filter(
                WaterSource.status_terakhir.in_(("WASPADA", "TIDAK_LAYAK"))
            ).count(),
        },
        "pending_sources": WaterSource.query.filter_by(
            status_verifikasi="menunggu"
        ).count(),
        "pending_sources_without_coordinates": WaterSource.query.filter(
            WaterSource.status_verifikasi == "menunggu",
            or_(WaterSource.lat.is_(None), WaterSource.lng.is_(None)),
        ).count(),
        "source_verification_counts": dict(
            db.session.query(
                WaterSource.status_verifikasi, func.count(WaterSource.id)
            )
            .group_by(WaterSource.status_verifikasi)
            .all()
        ),
        "source_origin_counts": dict(
            db.session.query(WaterSource.sumber_data, func.count(WaterSource.id))
            .group_by(WaterSource.sumber_data)
            .all()
        ),
        "iot_status": {
            "registered": IotDevice.query.count(),
            "enabled": active_device_query.count(),
            "recently_seen": active_device_query.filter(
                IotDevice.last_seen >= last_seen_cutoff
            ).count(),
            "last_ingested_at": db.session.query(
                func.max(IotDevice.last_ingested_at)
            ).scalar(),
        },
        "recent_lab_activities": (
            LabActivityLog.query.options(
                joinedload(LabActivityLog.actor),
                joinedload(LabActivityLog.sample),
            )
            .order_by(LabActivityLog.created_at.desc(), LabActivityLog.id.desc())
            .limit(6)
            .all()
        ),
        "priority_tasks": priority_tasks[:8],
    }


def _lab_completion_chart():
    today = date.today()
    start_date = today - timedelta(days=6)
    counts = {start_date + timedelta(days=index): 0 for index in range(7)}
    result_dates = (
        db.session.query(func.date(TestResult.created_at), func.count(TestResult.id))
        .filter(TestResult.created_at >= datetime.combine(start_date, time.min))
        .group_by(func.date(TestResult.created_at))
        .all()
    )
    for result_date, count in result_dates:
        if isinstance(result_date, str):
            result_date = date.fromisoformat(result_date)
        if result_date in counts:
            counts[result_date] = count
    chart = [
        {"date": day, "label": day.strftime("%d/%m"), "count": count}
        for day, count in counts.items()
    ]
    return chart, max(counts.values(), default=0)


@pages_bp.get("/")
def landing():
    return render_template(
        "landing.html",
        metrics=_workspace_metrics(public_only=True),
        telemetry_thresholds=get_active_thresholds(),
    )


@pages_bp.get("/publik")
def publik():
    all_sources = (
        WaterSource.query.filter_by(status_verifikasi="terverifikasi")
        .order_by(WaterSource.nama)
        .all()
    )
    try:
        search_results = search_water_sources(request.args, verified_only=True)
    except ValueError as error:
        flash(str(error), "error")
        search_results = []
    sources = [result.source for result in search_results]
    latest_results = {}
    for result in (
        TestResult.query.join(WaterSource)
        .filter(
            WaterSource.status_verifikasi == "terverifikasi",
            TestResult.review_status.in_(
                ("tervalidasi_internal", "tidak_perlu_telaah")
            ),
        )
        .order_by(TestResult.created_at.desc(), TestResult.id.desc())
        .all()
    ):
        latest_results.setdefault(result.source_id, result)
    source_ika_scores = {
        source_id: calculate_ika(
            result.ph, result.tds_mgl, result.kekeruhan_ntu
        )["score"]
        for source_id, result in latest_results.items()
        if result.kekeruhan_ntu is not None
    }
    measured = len(latest_results)
    classified = sum(result.vonis is not None for result in latest_results.values())
    clean = sum(result.vonis == "BERSIH" for result in latest_results.values())
    index = round(clean * 100 / classified, 1) if classified else None
    ika_summary = build_ika_analytics(
        start_date=date.today() - timedelta(days=29),
        end_date=date.today(),
        period="monthly",
    )
    return render_template(
        "publik/index.html",
        measured_count=measured,
        classified_count=classified,
        clean_count=clean,
        clean_index=index,
        source_count=len(all_sources),
        all_sources=all_sources,
        sources=sources,
        latest_results=latest_results,
        source_ika_scores=source_ika_scores,
        regions=region_filter_options(),
        search_filters=request.args,
        potential_impacts=upstream_pollution_impacts(),
        ika_summary=ika_summary,
        telemetry_thresholds=get_active_thresholds(),
    )


@pages_bp.get("/styleguide")
@role_required("admin")
def styleguide():
    source = WaterSource.query.order_by(WaterSource.id).first()
    return render_template(
        "styleguide.html",
        source_id=source.id if source else None,
    )


@pages_bp.get("/petugas/dashboard")
@role_required("petugas_lab", "admin")
def petugas_dashboard():
    lab_chart, lab_chart_max = _lab_completion_chart()
    return render_template(
        "dashboard.html",
        dashboard_role="Petugas laboratorium",
        lab_chart=lab_chart,
        lab_chart_max=lab_chart_max,
        **_workspace_overview(),
    )


@pages_bp.get("/admin/dashboard")
@role_required("admin")
def admin_dashboard():
    region_tree, contaminated_count = region_dashboard_data()
    return render_template(
        "admin/dashboard.html",
        region_tree=region_tree,
        contaminated_count=contaminated_count,
        analytics_regions=region_filter_options(),
        **_admin_dashboard_data(),
        **_workspace_overview(),
    )


@pages_bp.route("/warga/terdekat", methods=["GET", "POST"])
@role_required("warga")
def warga_terdekat():
    try:
        map_results = search_water_sources(
            request.args, verified_only=True, owner_id=g.user.id
        )
    except ValueError as error:
        flash(str(error), "error")
        map_results = []
    map_sources = []
    for item in map_results:
        source = item.source
        result = item.latest_result
        map_sources.append(
            {
                "id": source.id,
                "name": source.nama,
                "type": source.tipe,
                "region": source.region.nama if source.region else None,
                "lat": source.lat,
                "lng": source.lng,
                "verification_status": source.status_verifikasi,
                "has_result": result is not None,
                "quality_parameters": (
                    [
                        {
                            "key": key,
                            "name": label,
                            "value": value,
                            "unit": unit,
                            "gauge_percent": quality_gauge_percent(key, value),
                        }
                        for key, label, value, unit in (
                            ("ph", "pH", result.ph, ""),
                            (
                                "kekeruhan_ntu",
                                "Kekeruhan",
                                result.kekeruhan_ntu,
                                "NTU",
                            ),
                            ("tds_mgl", "TDS", result.tds_mgl, "mg/L"),
                            (
                                "sisa_klorin_mgl",
                                "Sisa klorin",
                                result.sisa_klorin_mgl,
                                "mg/L",
                            ),
                        )
                    ]
                    if result is not None
                    else []
                ),
                "quality_status": (
                    result.vonis
                    if result is not None and result.vonis
                    else "belum_diklasifikasikan"
                    if result is not None
                    else "belum_diperiksa"
                ),
                "review_status": result.review_status if result else None,
                "result_id": result.id if result else None,
                "result_url": (
                    url_for("warga.hasil_detail", result_id=result.id)
                    if result
                    else None
                ),
                "latest_test_at": (
                    (
                        result.tanggal_pengambilan.isoformat()
                        if result.tanggal_pengambilan
                        else result.created_at.isoformat()
                    )
                    if result
                    else None
                ),
                "source_url": url_for(
                    "warga.riwayat_sumber", source_id=source.id
                ),
                "sample_url": url_for(
                    "warga.sampel_baru", source_id=source.id
                ),
            }
        )
    sources = (
        WaterSource.query.filter_by(status_verifikasi="terverifikasi")
        .order_by(WaterSource.nama)
        .all()
    )
    result = None
    selected_source_id = None
    if request.method == "POST":
        try:
            selected_source_id = int(request.form.get("source_id", ""))
            result = nearest_clean_source(selected_source_id)
        except (ValueError, LookupError) as error:
            flash(str(error), "error")
            selected_source_id = None
        return render_template(
            "warga/terdekat.html",
            sources=sources,
            result=result,
            selected_source_id=selected_source_id,
            map_sources=map_sources,
            map_filters=request.args,
            regions=region_filter_options(),
            review_status_labels=REVIEW_STATUS_LABELS,
        )
    return render_template(
        "warga/terdekat.html",
        sources=sources,
        result=result,
        selected_source_id=None,
        map_sources=map_sources,
        map_filters=request.args,
        regions=region_filter_options(),
        review_status_labels=REVIEW_STATUS_LABELS,
    )
