REVIEW_STATUS_LABELS = {
    "menunggu_telaah": "Menunggu validasi internal",
    "tervalidasi_internal": "Tervalidasi internal",
    "perlu_pemeriksaan_ulang": "Perlu pemeriksaan ulang",
    "tidak_perlu_telaah": "Tidak memerlukan telaah internal",
}
PUBLIC_RESULT_REVIEW_STATUSES = {
    "tervalidasi_internal",
    "tidak_perlu_telaah",
}
GAUGE_DISPLAY_MAXIMA = {
    "ph": 14,
    "kekeruhan_ntu": 1000,
    "tds_mgl": 5000,
    "sisa_klorin_mgl": 5,
}


def quality_gauge_percent(key, value):
    """Scale a reading against its display range, not a quality threshold."""
    if value is None:
        return 0
    maximum = GAUGE_DISPLAY_MAXIMA[key]
    return round(max(0, min(100, float(value) / maximum * 100)), 1)


def warga_can_view_result(result, user_id):
    """Allow owners to see their results and verified sources' final results."""
    if result.sample is not None and result.sample.diajukan_oleh == user_id:
        return True
    return (
        result.source.status_verifikasi == "terverifikasi"
        and result.review_status in PUBLIC_RESULT_REVIEW_STATUSES
    )


def result_parameter_context(result):
    """Build measured parameters without borrowing current thresholds for old data."""
    config = result.threshold_config
    reference = None
    if config is not None:
        _, separator, reference = config.catatan.partition(" | Basis: ")
        if (
            not separator
            or not reference.strip()
            or "nilai contoh aquatrace" in reference.casefold()
        ):
            reference = None
    comparison_available = reference is not None
    parameters = [
        {
            "key": "ph",
            "name": "pH",
            "value": result.ph,
            "unit": "",
            "gauge_percent": quality_gauge_percent("ph", result.ph),
            "matches": (
                config.ph_min <= result.ph <= config.ph_max
                if comparison_available
                else None
            ),
            "comparison": (
                f"{config.ph_min:g} - {config.ph_max:g}"
                if comparison_available
                else None
            ),
        },
        {
            "key": "tds_mgl",
            "name": "TDS",
            "value": result.tds_mgl,
            "unit": "mg/L",
            "gauge_percent": quality_gauge_percent("tds_mgl", result.tds_mgl),
            "matches": (
                result.tds_mgl <= config.tds_max_mgl
                if comparison_available
                else None
            ),
            "comparison": (
                f"≤ {config.tds_max_mgl:g}"
                if comparison_available
                else None
            ),
        },
    ]
    if result.kekeruhan_ntu is not None:
        parameters.append(
            {
                "key": "kekeruhan_ntu",
                "name": "Kekeruhan",
                "value": result.kekeruhan_ntu,
                "unit": "NTU",
                "gauge_percent": quality_gauge_percent(
                    "kekeruhan_ntu", result.kekeruhan_ntu
                ),
                "matches": (
                    result.kekeruhan_ntu <= config.kekeruhan_max_ntu
                    if comparison_available
                    else None
                ),
                "comparison": (
                    f"≤ {config.kekeruhan_max_ntu:g}"
                    if comparison_available
                    else None
                ),
            }
        )
    if result.sisa_klorin_mgl is not None:
        parameters.append(
            {
                "key": "sisa_klorin_mgl",
                "name": "Sisa klorin",
                "value": result.sisa_klorin_mgl,
                "unit": "mg/L",
                "gauge_percent": quality_gauge_percent(
                    "sisa_klorin_mgl", result.sisa_klorin_mgl
                ),
                "matches": (
                    config.sisa_klorin_min_mgl
                    <= result.sisa_klorin_mgl
                    <= config.sisa_klorin_max_mgl
                    if comparison_available
                    else None
                ),
                "comparison": (
                    f"{config.sisa_klorin_min_mgl:g} - "
                    f"{config.sisa_klorin_max_mgl:g}"
                    if comparison_available
                    else None
                ),
            }
        )
    return {
        "parameters": parameters,
        "comparison_available": comparison_available,
        "reference": reference.strip() if comparison_available else None,
    }
