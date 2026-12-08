from collections import defaultdict
from datetime import date, datetime, timedelta
import math

from app import db
from app.models import Region, TestResult, WaterSource
from app.services.wilayah import region_subtree_ids

IKA_WEIGHTS = {"ph": 0.4, "tds": 0.3, "turbidity": 0.3}


def ika_category(score):
    if score >= 90:
        return "Sangat Baik"
    if score >= 75:
        return "Baik"
    if score >= 50:
        return "Sedang"
    return "Buruk"


def calculate_ika(ph, tds_mgl, kekeruhan_ntu):
    """Return a transparent, screening-only 0-100 AquaTrace quality score."""
    try:
        ph = float(ph)
        tds_mgl = float(tds_mgl)
        kekeruhan_ntu = float(kekeruhan_ntu)
    except (TypeError, ValueError) as error:
        raise ValueError("Parameter IKA harus berupa angka.") from error
    if (
        not all(math.isfinite(value) for value in (ph, tds_mgl, kekeruhan_ntu))
        or not 0 <= ph <= 14
        or not 0 <= tds_mgl <= 5000
        or not 0 <= kekeruhan_ntu <= 1000
    ):
        raise ValueError("Parameter IKA berada di luar rentang pengukuran.")

    components = {
        "ph": max(0.0, 100.0 - 20.0 * abs(ph - 7.5)),
        "tds": max(0.0, 100.0 * (1.0 - tds_mgl / 1000.0)),
        "turbidity": max(0.0, 100.0 * (1.0 - kekeruhan_ntu / 50.0)),
    }
    score = round(
        sum(components[name] * weight for name, weight in IKA_WEIGHTS.items()), 1
    )
    return {
        "score": score,
        "category": ika_category(score),
        "components": components,
    }


def _bucket_start(value, period):
    if period == "weekly":
        return value - timedelta(days=value.weekday())
    return value.replace(day=1)


def build_ika_analytics(
    start_date=None, end_date=None, period="weekly", region_id=None
):
    """Aggregate historical screening scores into time and region summaries."""
    today = date.today()
    end_date = end_date or today
    start_date = start_date or end_date - timedelta(days=89)
    if period not in {"weekly", "monthly"}:
        raise ValueError("Periode harus weekly atau monthly.")
    if start_date > end_date:
        raise ValueError("Tanggal mulai tidak boleh melewati tanggal akhir.")

    region_ids = None
    if region_id is not None:
        region_ids = region_subtree_ids(region_id)

    query = (
        db.session.query(TestResult, Region.id, Region.nama)
        .join(WaterSource, WaterSource.id == TestResult.source_id)
        .outerjoin(Region, Region.id == WaterSource.region_id)
        .filter(
            WaterSource.status_verifikasi == "terverifikasi",
            TestResult.review_status.in_(
                ("tervalidasi_internal", "tidak_perlu_telaah")
            ),
            TestResult.created_at >= datetime.combine(start_date, datetime.min.time()),
            TestResult.created_at
            < datetime.combine(end_date + timedelta(days=1), datetime.min.time()),
        )
    )
    if region_ids is not None:
        query = query.filter(WaterSource.region_id.in_(region_ids))

    trends = defaultdict(lambda: {"score_sum": 0.0, "count": 0})
    regions = defaultdict(lambda: {"score_sum": 0.0, "count": 0, "name": ""})
    total_score = 0.0
    result_count = 0
    for result, current_region_id, region_name in query.order_by(
        TestResult.created_at, TestResult.id
    ):
        if result.kekeruhan_ntu is None:
            continue
        score = calculate_ika(
            result.ph, result.tds_mgl, result.kekeruhan_ntu
        )["score"]
        bucket_date = _bucket_start(result.created_at.date(), period)
        trends[bucket_date]["score_sum"] += score
        trends[bucket_date]["count"] += 1
        region_key = current_region_id
        regions[region_key]["name"] = region_name or "Wilayah belum ditentukan"
        regions[region_key]["score_sum"] += score
        regions[region_key]["count"] += 1
        total_score += score
        result_count += 1

    trend_items = [
        {
            "period_start": bucket.isoformat(),
            "average_score": round(values["score_sum"] / values["count"], 1),
            "result_count": values["count"],
        }
        for bucket, values in sorted(trends.items())
    ]
    region_items = [
        {
            "region_id": region_key,
            "region_name": values["name"],
            "average_score": round(values["score_sum"] / values["count"], 1),
            "result_count": values["count"],
        }
        for region_key, values in regions.items()
    ]
    region_items.sort(
        key=lambda item: (-item["average_score"], item["region_name"].casefold())
    )
    average_score = round(total_score / result_count, 1) if result_count else None
    return {
        "period": period,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "result_count": result_count,
        "average_score": average_score,
        "category": ika_category(average_score) if average_score is not None else None,
        "trend": trend_items,
        "regions": region_items,
    }
