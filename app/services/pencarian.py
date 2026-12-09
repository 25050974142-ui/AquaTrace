from dataclasses import dataclass
from datetime import date
import math

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import aliased, joinedload

from app import db
from app.models import Region, Sample, TestResult, User, WaterSource
from app.services.wilayah import region_subtree_ids

SOURCE_TYPES = {"sumur", "sungai", "pdam", "mata_air"}
QUALITY_STATUSES = {
    "BERSIH": "BERSIH",
    "WASPADA": "WASPADA",
    "TIDAK_LAYAK": "TIDAK_LAYAK",
    "BELUM_DIUJI": "BELUM_DIUJI",
    "belum_diuji": "BELUM_DIUJI",
    "belum_ada": "BELUM_DIUJI",
    "belum_diklasifikasikan": "BELUM_DIUJI",
}
VERIFICATION_STATUSES = {"menunggu", "terverifikasi", "ditolak"}
MEASUREMENT_RANGES = {
    "ph": (0.0, 14.0),
    "tds": (0.0, 5000.0),
    "kekeruhan": (0.0, 1000.0),
}


@dataclass(frozen=True)
class SourceSearchResult:
    source: WaterSource
    latest_result: TestResult | None
    status: str


def _parse_number(filters, name):
    raw = filters.get(name, "")
    if raw is None or not str(raw).strip():
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Filter {name} harus berupa angka.") from error
    minimum, maximum = MEASUREMENT_RANGES[name.removesuffix("_min").removesuffix("_max")]
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"Filter {name} berada di luar rentang pengukuran.")
    return value


def _parse_date(filters, name):
    raw = filters.get(name, "")
    if raw is None or not str(raw).strip():
        return None
    try:
        return date.fromisoformat(str(raw).strip())
    except ValueError as error:
        raise ValueError(f"Filter {name} harus berupa tanggal YYYY-MM-DD.") from error


def search_water_sources(
    filters=None,
    *,
    verified_only=False,
    owner_id=None,
    citizen_reports_only=False,
    exclude_osm=False,
):
    """Search sources by combined server-side filters and their latest test."""
    filters = filters or {}
    keyword = str(filters.get("q", "") or "").strip()
    if len(keyword) > 160:
        raise ValueError("Kata kunci maksimal 160 karakter.")

    raw_region_id = str(filters.get("region_id", "") or "").strip()
    if raw_region_id:
        try:
            region_id = int(raw_region_id)
        except ValueError as error:
            raise ValueError("Filter wilayah tidak valid.") from error
        region_ids = region_subtree_ids(region_id)
    else:
        region_ids = None

    source_type = str(filters.get("tipe", "") or "").strip()
    if source_type and source_type not in SOURCE_TYPES:
        raise ValueError("Filter jenis sumber tidak valid.")
    raw_verification_status = str(
        filters.get("status_verifikasi", "") or ""
    ).strip()
    if raw_verification_status and raw_verification_status not in VERIFICATION_STATUSES:
        raise ValueError("Filter status verifikasi tidak valid.")
    raw_status = str(filters.get("status", "") or "").strip()
    if raw_status and raw_status not in QUALITY_STATUSES:
        raise ValueError("Filter status kualitas tidak valid.")
    status = QUALITY_STATUSES.get(raw_status)

    bounds = {
        name: _parse_number(filters, name)
        for name in (
            "ph_min",
            "ph_max",
            "tds_min",
            "tds_max",
            "kekeruhan_min",
            "kekeruhan_max",
        )
    }
    for metric in MEASUREMENT_RANGES:
        lower = bounds[f"{metric}_min"]
        upper = bounds[f"{metric}_max"]
        if lower is not None and upper is not None and lower > upper:
            raise ValueError(f"Batas minimum {metric} melebihi batas maksimum.")

    date_from = _parse_date(filters, "date_from")
    date_to = _parse_date(filters, "date_to")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValueError("Tanggal mulai tidak boleh melewati tanggal akhir.")

    ranked_results_query = db.session.query(
        TestResult.id.label("result_id"),
        TestResult.source_id.label("source_id"),
        func.row_number()
        .over(
            partition_by=TestResult.source_id,
            order_by=(TestResult.created_at.desc(), TestResult.id.desc()),
        )
        .label("position"),
    )
    if verified_only:
        visible_results = [
            TestResult.review_status.in_(
                ("tervalidasi_internal", "tidak_perlu_telaah")
            )
        ]
        if owner_id is not None:
            visible_results.append(
                TestResult.sample.has(Sample.diajukan_oleh == owner_id)
            )
        ranked_results_query = ranked_results_query.filter(or_(*visible_results))
    ranked_results = ranked_results_query.subquery()
    latest_result = aliased(TestResult)
    query = (
        db.session.query(WaterSource, latest_result)
        .options(joinedload(WaterSource.region))
        .outerjoin(
            ranked_results,
            and_(
                ranked_results.c.source_id == WaterSource.id,
                ranked_results.c.position == 1,
            ),
        )
        .outerjoin(latest_result, latest_result.id == ranked_results.c.result_id)
    )
    if verified_only:
        visibility = [WaterSource.status_verifikasi == "terverifikasi"]
        if owner_id is not None:
            visibility.append(
                and_(
                    WaterSource.dibuat_oleh == owner_id,
                    WaterSource.status_verifikasi != "terverifikasi",
                )
            )
        query = query.filter(or_(*visibility))
    if citizen_reports_only:
        query = query.filter(
            WaterSource.sumber_data == "laporan",
            WaterSource.creator.has(User.role == "warga"),
        )
    if exclude_osm:
        query = query.filter(WaterSource.sumber_data != "osm")
    if raw_verification_status:
        query = query.filter(
            WaterSource.status_verifikasi == raw_verification_status
        )
    if keyword:
        escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(WaterSource.nama.ilike(f"%{escaped}%", escape="\\"))
    if region_ids is not None:
        query = query.filter(WaterSource.region_id.in_(region_ids))
    if source_type:
        query = query.filter(WaterSource.tipe == source_type)
    status_expression = case(
        (latest_result.vonis.in_(("BERSIH", "WASPADA", "TIDAK_LAYAK")), latest_result.vonis),
        else_="BELUM_DIUJI",
    )
    if status:
        query = query.filter(status_expression == status)
    for name, column in (
        ("ph", latest_result.ph),
        ("tds", latest_result.tds_mgl),
        ("kekeruhan", latest_result.kekeruhan_ntu),
    ):
        lower = bounds[f"{name}_min"]
        upper = bounds[f"{name}_max"]
        if lower is not None:
            query = query.filter(column >= lower)
        if upper is not None:
            query = query.filter(column <= upper)

    test_date = func.coalesce(
        latest_result.tanggal_pengambilan,
        func.date(latest_result.created_at),
    )
    if date_from is not None:
        query = query.filter(test_date >= date_from.isoformat())
    if date_to is not None:
        query = query.filter(test_date <= date_to.isoformat())

    rows = query.order_by(WaterSource.nama, WaterSource.id).all()
    return [
        SourceSearchResult(
            source=source,
            latest_result=result,
            status=(
                result.vonis
                if result is not None and result.vonis
                else "BELUM_DIUJI"
            ),
        )
        for source, result in rows
    ]


def region_filter_options():
    """Return display-ready region options for shared source-search forms."""
    return Region.query.order_by(Region.level, Region.nama, Region.id).all()
