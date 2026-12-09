import json
import math

from flask import has_app_context
from sqlalchemy import inspect, update

from app import db
from app.config import thresholds
from app.ds.stack import Stack
from app.ds.tree import DecisionNode, DecisionTree
from app.models import (
    DiagnosisThresholdConfig,
    Sample,
    TestResult,
    WaterQualityParameter,
    WaterSource,
)
from app.services.lab_activity import record_lab_activity
from app.services.undo import record_action

MASTER_PARAMETERS = (
    {
        "code": "ph",
        "name": "pH",
        "unit": "",
        "minimum_key": "PH_MIN",
        "maximum_key": "PH_MAX",
    },
    {
        "code": "turbidity",
        "name": "Kekeruhan",
        "unit": "NTU",
        "minimum_key": None,
        "maximum_key": "KEKERUHAN_MAX_NTU",
    },
    {
        "code": "tds",
        "name": "Total Dissolved Solids (TDS)",
        "unit": "mg/L",
        "minimum_key": None,
        "maximum_key": "TDS_MAX_MGL",
    },
    {
        "code": "residual_chlorine",
        "name": "Sisa Klorin",
        "unit": "mg/L",
        "minimum_key": "SISA_KLORIN_MIN_MGL",
        "maximum_key": "SISA_KLORIN_MAX_MGL",
    },
)
MASTER_PARAMETER_REFERENCE = "Nilai contoh AquaTrace; belum diverifikasi."
PERMENKES_THRESHOLD_NOTE = (
    "Preset: air_minum_permenkes | Basis: Permenkes No. 2 Tahun 2023 "
    "(perlu verifikasi manusia; bukan klaim baku mutu)"
)

MEASUREMENT_FIELDS = {
    "ph": {"label": "pH", "unit": "", "minimum": 0.0, "maximum": 14.0},
    "kekeruhan_ntu": {
        "label": "Kekeruhan",
        "unit": "NTU",
        "minimum": 0.0,
        "maximum": 1000.0,
    },
    "tds_mgl": {
        "label": "TDS",
        "unit": "mg/L",
        "minimum": 0.0,
        "maximum": 5000.0,
    },
    "sisa_klorin_mgl": {
        "label": "Sisa klorin",
        "unit": "mg/L",
        "minimum": 0.0,
        "maximum": 5.0,
    },
}
MEASUREMENT_ORDER = ("ph", "kekeruhan_ntu", "tds_mgl", "sisa_klorin_mgl")


def synchronize_master_parameters(active_thresholds):
    """Keep the parameter catalog as a projection of active diagnosis values."""
    for values in MASTER_PARAMETERS:
        parameter = WaterQualityParameter.query.filter_by(
            code=values["code"]
        ).one_or_none()
        if parameter is None:
            parameter = WaterQualityParameter(code=values["code"])
            db.session.add(parameter)
        parameter.name = values["name"]
        parameter.unit = values["unit"]
        parameter.minimum = (
            active_thresholds[values["minimum_key"]]
            if values["minimum_key"]
            else None
        )
        parameter.maximum = active_thresholds[values["maximum_key"]]
        parameter.reference = MASTER_PARAMETER_REFERENCE
    return len(MASTER_PARAMETERS)


def synchronize_threshold_config():
    """Append a current threshold version only when the latest values differ."""
    expected = {
        "ph_min": thresholds.PH_MIN,
        "ph_max": thresholds.PH_MAX,
        "kekeruhan_max_ntu": thresholds.KEKERUHAN_MAX_NTU,
        "tds_max_mgl": thresholds.TDS_MAX_MGL,
        "sisa_klorin_min_mgl": thresholds.SISA_KLORIN_MIN_MGL,
        "sisa_klorin_max_mgl": thresholds.SISA_KLORIN_MAX_MGL,
    }
    current = DiagnosisThresholdConfig.query.order_by(
        DiagnosisThresholdConfig.updated_at.desc(),
        DiagnosisThresholdConfig.id.desc(),
    ).first()
    if current is not None and all(
        getattr(current, key) == value for key, value in expected.items()
    ):
        return current, False

    current = DiagnosisThresholdConfig(**expected, catatan=PERMENKES_THRESHOLD_NOTE)
    db.session.add(current)
    db.session.flush()
    return current, True


def diagnosis_threshold_presets():
    return [
        {
            "id": "air_minum_permenkes",
            "label": (
                "Screening air minum · verifikasi ke Permenkes No. 2 Tahun 2023"
            ),
            "source": (
                "Permenkes No. 2 Tahun 2023 (perlu verifikasi manusia; "
                "bukan klaim baku mutu)"
            ),
            "ph_min": 6.5,
            "ph_max": 8.5,
            "kekeruhan_max_ntu": 3.0,
            "tds_max_mgl": 300.0,
            "sisa_klorin_min_mgl": 0.2,
            "sisa_klorin_max_mgl": 0.5,
            "turbidity_note": "",
        },
        {
            "id": "sungai_kelas_i",
            "label": "Screening sungai Kelas I · verifikasi ke PP No. 22 Tahun 2021",
            "source": (
                "PP No. 22 Tahun 2021, Lampiran VI "
                "(perlu verifikasi manusia; bukan klaim baku mutu)"
            ),
            "ph_min": 6.0,
            "ph_max": 9.0,
            "kekeruhan_max_ntu": 5.0,
            "tds_max_mgl": 1000.0,
            "sisa_klorin_min_mgl": 0.2,
            "sisa_klorin_max_mgl": 0.5,
            "turbidity_note": (
                "Batas kekeruhan 5 NTU adalah nilai screening AquaTrace; "
                "Lampiran VI menetapkan TSS, bukan kekeruhan."
            ),
        },
        {
            "id": "sungai_kelas_ii",
            "label": "Screening sungai Kelas II · verifikasi ke PP No. 22 Tahun 2021",
            "source": (
                "PP No. 22 Tahun 2021, Lampiran VI "
                "(perlu verifikasi manusia; bukan klaim baku mutu)"
            ),
            "ph_min": 6.0,
            "ph_max": 9.0,
            "kekeruhan_max_ntu": 5.0,
            "tds_max_mgl": 1000.0,
            "sisa_klorin_min_mgl": 0.2,
            "sisa_klorin_max_mgl": 0.5,
            "turbidity_note": (
                "Batas kekeruhan 5 NTU adalah nilai screening AquaTrace; "
                "Lampiran VI menetapkan TSS, bukan kekeruhan."
            ),
        },
        {
            "id": "default_aquatrace",
            "label": "Default AquaTrace (nilai contoh)",
            "source": None,
            "ph_min": thresholds.PH_MIN,
            "ph_max": thresholds.PH_MAX,
            "kekeruhan_max_ntu": thresholds.KEKERUHAN_MAX_NTU,
            "tds_max_mgl": thresholds.TDS_MAX_MGL,
            "sisa_klorin_min_mgl": thresholds.SISA_KLORIN_MIN_MGL,
            "sisa_klorin_max_mgl": thresholds.SISA_KLORIN_MAX_MGL,
            "turbidity_note": "",
        },
    ]


def get_active_thresholds():
    """Return the latest persisted thresholds, or the legacy example defaults."""
    values = {
        "PH_MIN": thresholds.PH_MIN,
        "PH_MAX": thresholds.PH_MAX,
        "KEKERUHAN_MAX_NTU": thresholds.KEKERUHAN_MAX_NTU,
        "TDS_MAX_MGL": thresholds.TDS_MAX_MGL,
        "SISA_KLORIN_MIN_MGL": thresholds.SISA_KLORIN_MIN_MGL,
        "SISA_KLORIN_MAX_MGL": thresholds.SISA_KLORIN_MAX_MGL,
        "IS_EXAMPLE": True,
        "REGULATION_SOURCE": None,
        "CONFIG_ID": None,
    }
    if not has_app_context():
        return values

    from app.models import DiagnosisThresholdConfig

    if not inspect(db.engine).has_table(DiagnosisThresholdConfig.__tablename__):
        return values
    config = DiagnosisThresholdConfig.query.order_by(
        DiagnosisThresholdConfig.updated_at.desc(),
        DiagnosisThresholdConfig.id.desc(),
    ).first()
    if config is not None:
        presets = {item["id"]: item for item in diagnosis_threshold_presets()}
        preset_id = config.catatan.partition(" | ")[0].removeprefix("Preset: ")
        preset = presets.get(preset_id)
        values.update(
            {
                "PH_MIN": config.ph_min,
                "PH_MAX": config.ph_max,
                "KEKERUHAN_MAX_NTU": config.kekeruhan_max_ntu,
                "TDS_MAX_MGL": config.tds_max_mgl,
                "SISA_KLORIN_MIN_MGL": config.sisa_klorin_min_mgl,
                "SISA_KLORIN_MAX_MGL": config.sisa_klorin_max_mgl,
                "IS_EXAMPLE": True,
                "REGULATION_SOURCE": preset["source"] if preset else None,
                "CONFIG_ID": config.id,
            }
        )
    return values


def build_decision_tree(active_thresholds=None):
    """Construct the screening tree from the active threshold configuration."""
    active = active_thresholds or get_active_thresholds()
    clean = DecisionNode(verdict="BERSIH", message="Indikasi screening: BERSIH.")
    warning_tds = DecisionNode(verdict="WASPADA", message="Indikasi screening: WASPADA.")
    warning_turbidity = DecisionNode(
        verdict="WASPADA", message="Indikasi screening: WASPADA."
    )
    warning_chlorine = DecisionNode(
        verdict="WASPADA",
        message="Indikasi screening: WASPADA (sisa klorin di luar rentang screening).",
    )
    ph_too_high = DecisionNode(
        feature="ph",
        operator=">",
        threshold=active["PH_MAX"],
        when_true=DecisionNode(
            verdict="TIDAK_LAYAK",
            message="Indikasi screening: TIDAK_LAYAK (pH di atas rentang contoh).",
        ),
        when_false=DecisionNode(
            feature="kekeruhan_ntu",
            operator=">",
            threshold=active["KEKERUHAN_MAX_NTU"],
            when_true=warning_turbidity,
            when_false=DecisionNode(
                feature="tds_mgl",
                operator=">",
                threshold=active["TDS_MAX_MGL"],
                when_true=warning_tds,
                when_false=DecisionNode(
                    feature="sisa_klorin_mgl",
                    operator="<",
                    threshold=active["SISA_KLORIN_MIN_MGL"],
                    when_true=warning_chlorine,
                    when_false=DecisionNode(
                        feature="sisa_klorin_mgl",
                        operator=">",
                        threshold=active["SISA_KLORIN_MAX_MGL"],
                        when_true=warning_chlorine,
                        when_false=clean,
                    ),
                ),
            ),
        ),
    )
    return DecisionTree(
        DecisionNode(
            feature="ph",
            operator="<",
            threshold=active["PH_MIN"],
            when_true=DecisionNode(
                verdict="TIDAK_LAYAK",
                message="Indikasi screening: TIDAK_LAYAK (pH di bawah rentang contoh).",
            ),
            when_false=ph_too_high,
        )
    )


def evaluate_measurements(data, active_thresholds=None):
    """Validate physical ranges, evaluate the recursive tree, and explain it."""
    normalized = validate_measurements(data)
    verdict, trace = build_decision_tree(active_thresholds).evaluate(normalized)
    feature_labels = {
        "ph": ("pH", ""),
        "kekeruhan_ntu": ("Kekeruhan", " NTU"),
        "tds_mgl": ("TDS", " mg/L"),
        "sisa_klorin_mgl": ("Sisa klorin", " mg/L"),
    }
    readable = []
    for step in trace:
        feature = next((name for name in feature_labels if step.startswith(name + " ")), None)
        if feature:
            label, unit = feature_labels[feature]
            step = f"{label}{step[len(feature):]}{unit}"
        readable.append(step)
    return verdict, readable


def validate_measurements(data):
    """Validate all physical measurement bounds and reject non-finite numbers."""
    normalized = {}
    errors = {}
    for field, spec in MEASUREMENT_FIELDS.items():
        try:
            value = float(data[field])
        except (KeyError, TypeError, ValueError):
            errors[field] = "Masukkan nilai angka yang valid."
            continue
        if not math.isfinite(value) or not spec["minimum"] <= value <= spec["maximum"]:
            errors[field] = (
                f"Nilai harus antara {spec['minimum']:g} dan {spec['maximum']:g} "
                f"{spec['unit']}."
            )
            continue
        normalized[field] = value
    if errors:
        raise ValueError(json.dumps(errors, ensure_ascii=False))
    return normalized


def build_diagnosis_trail(measurements):
    """Rebuild the wizard's LIFO trail from persisted session measurements."""
    trail = Stack()
    for field in MEASUREMENT_ORDER:
        if field in measurements:
            trail.push({"field": field, "value": measurements[field]})
    return trail


def save_result(sample_id, tester_id, measurements):
    """Persist result, source status, sample status, and undo action atomically."""
    normalized = validate_measurements(measurements)
    active_thresholds = get_active_thresholds()
    verdict, trace = evaluate_measurements(normalized, active_thresholds)
    try:
        if db.session.get_bind().dialect.name == "mysql":
            sample = (
                Sample.query.filter_by(id=sample_id, status="diproses")
                .with_for_update()
                .first()
            )
            if sample is None:
                raise ValueError("Sampel tidak ditemukan atau tidak sedang diproses.")
            sample.status = "selesai"
        else:
            claimed_id = db.session.execute(
                update(Sample)
                .where(Sample.id == sample_id, Sample.status == "diproses")
                .values(status="selesai")
                .returning(Sample.id)
            ).scalar_one_or_none()
            if claimed_id is None:
                raise ValueError("Sampel tidak ditemukan atau tidak sedang diproses.")
            sample = db.session.get(Sample, claimed_id)

        source = (
            WaterSource.query.filter_by(id=sample.source_id)
            .with_for_update()
            .first()
        )
        if source is None:
            raise ValueError("Sumber air untuk sampel tidak ditemukan.")
        previous_source_status = source.status_terakhir
        result = TestResult(
            sample_id=sample.id,
            source_id=sample.source_id,
            ph=normalized["ph"],
            kekeruhan_ntu=normalized["kekeruhan_ntu"],
            tds_mgl=normalized["tds_mgl"],
            sisa_klorin_mgl=normalized["sisa_klorin_mgl"],
            vonis=verdict,
            jejak_keputusan=" → ".join(trace),
            diuji_oleh=tester_id,
            review_status="menunggu_telaah",
            threshold_config_id=active_thresholds["CONFIG_ID"],
        )
        db.session.add(result)
        source.status_terakhir = verdict
        db.session.flush()
        record_action(
            tester_id,
            "simpan_hasil",
            {"sample_id": sample.id, "result_id": result.id},
        )
        record_lab_activity(
            "hasil_disimpan",
            (
                f"Hasil #{result.id} untuk sampel #{sample.id} dari {source.nama} "
                "disimpan dan menunggu telaah internal."
            ),
            actor_id=tester_id,
            sample_id=sample.id,
            test_result_id=result.id,
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    from app.services.notifikasi import notify_lab_result

    notify_lab_result(sample, result, previous_source_status)
    return result


def undo_latest_result(tester_id):
    """Compatibility wrapper for undoing the user's most recent saved result."""
    from app.services.undo import undo_latest_result as undo_saved_result

    return undo_saved_result(tester_id)
