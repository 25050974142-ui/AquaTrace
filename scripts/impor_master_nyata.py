import csv
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app, db
from app.models import Region, WaterSource

ROOT = Path(__file__).resolve().parents[1]
NYATA_DIR = ROOT / "data" / "nyata"

VALID_LEVELS = {"provinsi", "kabupaten", "kota", "kecamatan", "desa"}
VALID_TYPES = {"sumur", "sungai", "pdam", "mata_air"}
VALID_SOURCES = {"osm", "publikasi", "resmi", "laporan"}
VALID_STATUS = {"belum_diuji", "BERSIH", "WASPADA", "TIDAK_LAYAK"}


def normalize_type(raw_type):
    val = (raw_type or "sumur").strip().lower()
    mapping = {
        "sumur_bor": "sumur",
        "sumur_gali": "sumur",
        "mata air": "mata_air",
        "kali": "sungai",
    }
    val = mapping.get(val, val)
    return val if val in VALID_TYPES else "sumur"


def get_or_create_region(nama, level, parent_id=None):
    level_clean = (level or "").strip().lower()
    if level_clean not in VALID_LEVELS:
        raise ValueError(f"Level wilayah tidak valid untuk '{nama}': {level}")
    region = Region.query.filter_by(
        nama=nama, level=level_clean, parent_id=parent_id
    ).first()
    if not region:
        region = Region(nama=nama, level=level_clean, parent_id=parent_id)
        db.session.add(region)
        db.session.flush()
    return region


def upsert_water_source(
    nama, tipe, region_id=None, lat=None, lng=None,
    status_terakhir="belum_diuji", sumber_data="resmi", referensi=None
):
    tipe_clean = normalize_type(tipe)
    sumber_clean = sumber_data if sumber_data in VALID_SOURCES else "resmi"
    status_clean = status_terakhir if status_terakhir in VALID_STATUS else "belum_diuji"

    source = WaterSource.query.filter_by(nama=nama, is_simulated=False).first()
    if source:
        source.tipe = tipe_clean
        if region_id is not None:
            source.region_id = region_id
        if lat is not None:
            source.lat = float(lat)
        if lng is not None:
            source.lng = float(lng)
        source.sumber_data = sumber_clean
        if referensi:
            source.referensi = referensi
    else:
        source = WaterSource(
            nama=nama,
            tipe=tipe_clean,
            region_id=region_id,
            lat=float(lat) if lat is not None else None,
            lng=float(lng) if lng is not None else None,
            status_terakhir=status_clean,
            status_sensor="belum_ada",
            sumber_data=sumber_clean,
            is_simulated=False,
            referensi=referensi,
        )
        db.session.add(source)
    db.session.flush()
    return source


def import_all():
    code_to_id = {}
    name_to_id = {}

    # 1. Impor hierarki wilayah BPS dari data/nyata/wilayah_administratif.json
    wilayah_json = NYATA_DIR / "wilayah_administratif.json"
    if wilayah_json.exists():
        payload = json.loads(wilayah_json.read_text(encoding="utf-8"))
        regions = payload.get("regions", [])
        regions_sorted = sorted(regions, key=lambda r: len(str(r.get("kode_bps") or "")))
        for item in regions_sorted:
            nama = (item.get("nama") or "").strip()
            level = (item.get("level") or "").strip().lower()
            kode_bps = str(item.get("kode_bps") or "").strip()
            parent_code = str(item.get("parent_code") or "").strip()
            if not nama:
                continue
            parent_id = code_to_id.get(parent_code) if parent_code else None
            reg = get_or_create_region(nama, level, parent_id=parent_id)
            if kode_bps:
                code_to_id[kode_bps] = reg.id
            name_to_id[nama.casefold()] = reg.id

    # 2. Impor titik pantau dari data/nyata/titik_pantau.json
    titik_json = NYATA_DIR / "titik_pantau.json"
    if titik_json.exists():
        payload = json.loads(titik_json.read_text(encoding="utf-8"))
        nodes = payload.get("verified_osm_nodes", [])
        for item in nodes:
            nama = (item.get("name") or item.get("nama") or "").strip()
            if not nama:
                continue
            r_code = str(item.get("region_code") or "").strip()
            region_id = code_to_id.get(r_code) if r_code else None
            refs = item.get("referensi")
            ref_text = ", ".join(refs) if isinstance(refs, list) else (refs or "OpenStreetMap")
            catatan = (item.get("catatan") or "").strip()
            if catatan:
                ref_text = f"{ref_text} | {catatan}"
            upsert_water_source(
                nama=nama,
                tipe=item.get("type") or "sungai",
                region_id=region_id,
                lat=item.get("lat"),
                lng=item.get("lng"),
                status_terakhir="belum_diuji",
                sumber_data=item.get("source_data") or "osm",
                referensi=ref_text,
            )

    # 3. Impor wilayah tambahan dari data/wilayah.csv (opsional)
    wilayah_csv = ROOT / "data" / "wilayah.csv"
    if wilayah_csv.exists():
        with wilayah_csv.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                nama = (row.get("nama") or row.get("name") or "").strip()
                level = (row.get("level") or "kecamatan").strip().lower()
                kode = (row.get("kode") or row.get("code") or "").strip()
                parent_ref = (row.get("parent_kode") or row.get("parent_nama") or "").strip()
                if not nama:
                    continue
                parent_id = code_to_id.get(parent_ref) or name_to_id.get(parent_ref.casefold())
                reg = get_or_create_region(nama, level, parent_id=parent_id)
                if kode:
                    code_to_id[kode] = reg.id
                name_to_id[nama.casefold()] = reg.id

    # 4. Impor sumber air tambahan dari data/sumber_air.csv (opsional)
    sumber_csv = ROOT / "data" / "sumber_air.csv"
    if sumber_csv.exists():
        with sumber_csv.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                nama = (row.get("nama") or row.get("name") or "").strip()
                if not nama:
                    continue
                r_ref = (row.get("wilayah_kode") or row.get("wilayah_nama") or "").strip()
                region_id = code_to_id.get(r_ref) or name_to_id.get(r_ref.casefold())
                upsert_water_source(
                    nama=nama,
                    tipe=row.get("tipe") or row.get("jenis") or "sumur",
                    region_id=region_id,
                    lat=row.get("lat") or row.get("latitude") or None,
                    lng=row.get("lng") or row.get("longitude") or None,
                    status_terakhir=row.get("status_terakhir") or "belum_diuji",
                    sumber_data="resmi",
                    referensi=(row.get("referensi") or "Input Resmi").strip(),
                )

    db.session.commit()
    print(
        f"Impor selesai! Total wilayah: {Region.query.count()}, "
        f"total sumber air: {WaterSource.query.count()}"
    )


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        import_all()
