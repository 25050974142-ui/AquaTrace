from datetime import date, timedelta

from flask import Blueprint, flash, render_template, request

from app.models import IotDevice, Sample, TestResult, WaterSource
from app.routes.auth import role_required
from app.services.jaringan import nearest_clean_source, upstream_pollution_impacts
from app.services.ika import build_ika_analytics
from app.services.pencarian import region_filter_options, search_water_sources
from app.services.telemetri import device_is_online
from app.services.wilayah import region_dashboard_data

pages_bp = Blueprint("pages", __name__)


def _workspace_metrics():
    devices = IotDevice.query.filter_by(aktif=True).all()
    online_devices = [
        device for device in devices if device.aktif and device_is_online(device)
    ]
    return {
        "sources": WaterSource.query.count(),
        "samples": Sample.query.count(),
        "waiting": Sample.query.filter_by(status="menunggu").count(),
        "priority_waiting": Sample.query.filter_by(
            status="menunggu", prioritas=True
        ).count(),
        "processing": Sample.query.filter_by(status="diproses").count(),
        "completed": Sample.query.filter_by(status="selesai").count(),
        "online_devices": len(online_devices),
        "active_sources": len({device.source_id for device in online_devices}),
    }


def _workspace_overview():
    return {
        "metrics": _workspace_metrics(),
        "recent_samples": Sample.query.order_by(
            Sample.created_at.desc(), Sample.id.desc()
        )
        .limit(5)
        .all(),
        "recent_results": TestResult.query.order_by(
            TestResult.created_at.desc(), TestResult.id.desc()
        )
        .limit(5)
        .all(),
    }


@pages_bp.get("/")
def landing():
    return render_template("landing.html", metrics=_workspace_metrics())


@pages_bp.get("/publik")
def publik():
    all_sources = WaterSource.query.order_by(WaterSource.nama).all()
    try:
        search_results = search_water_sources(request.args)
    except ValueError as error:
        flash(str(error), "error")
        search_results = []
    sources = [result.source for result in search_results]
    latest_results = {}
    for result in TestResult.query.order_by(
        TestResult.created_at.desc(), TestResult.id.desc()
    ).all():
        latest_results.setdefault(result.source_id, result)
    measured = len(latest_results)
    classified = sum(result.vonis is not None for result in latest_results.values())
    clean = sum(result.vonis == "BERSIH" for result in latest_results.values())
    devices = IotDevice.query.order_by(IotDevice.kode).all()
    active_source_ids = {
        device.source_id
        for device in devices
        if device.aktif and device_is_online(device)
    }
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
        active_source_count=len(active_source_ids),
        source_count=len(all_sources),
        device_statuses=[
            (device, device_is_online(device)) for device in devices
        ],
        all_sources=all_sources,
        sources=sources,
        latest_results=latest_results,
        device_ids=[device.id for device in devices],
        regions=region_filter_options(),
        search_filters=request.args,
        potential_impacts=upstream_pollution_impacts(),
        ika_summary=ika_summary,
    )


@pages_bp.get("/styleguide")
@role_required("admin")
def styleguide():
    source = WaterSource.query.order_by(WaterSource.id).first()
    device = IotDevice.query.order_by(IotDevice.id).first()
    return render_template(
        "styleguide.html",
        source_id=source.id if source else None,
        device_id=device.id if device else None,
    )


@pages_bp.get("/petugas/dashboard")
@role_required("petugas_lab", "admin")
def petugas_dashboard():
    return render_template(
        "dashboard.html",
        dashboard_role="Petugas laboratorium",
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
        **_workspace_overview(),
    )


@pages_bp.route("/warga/terdekat", methods=["GET", "POST"])
@role_required("warga")
def warga_terdekat():
    sources = WaterSource.query.order_by(WaterSource.nama).all()
    result = None
    selected_source_id = None
    if request.method == "POST":
        try:
            selected_source_id = int(request.form.get("source_id", ""))
            result = nearest_clean_source(selected_source_id)
        except (ValueError, LookupError) as error:
            flash(str(error), "error")
        return render_template(
            "warga/terdekat.html",
            sources=sources,
            result=result,
            selected_source_id=selected_source_id,
        )
    return render_template(
        "warga/terdekat.html", sources=sources, result=result, selected_source_id=None
    )
