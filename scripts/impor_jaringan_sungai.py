import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app, db
from app.models import RiverEdge, WaterSource

ROOT = Path(__file__).resolve().parents[1]
NYATA_DIR = ROOT / "data" / "nyata"

# Topologi hilir koridor Kali Surabaya -> percabangan Kali Jagir & Kali Mas
CORRIDOR_EDGES = [
    ("mlirip", "jagir-junction"),
    ("jagir-junction", "jagir-ngagel"),
    ("jagir-junction", "kali-mas-end"),
]


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def collect_chains(geom_data):
    node_lookup = {
        n["id"]: (float(n["lat"]), float(n["lon"]))
        for n in geom_data.get("osm_nodes", [])
        if "id" in n and "lat" in n and "lon" in n
    }
    chains = []
    for key in ("chains", "waterways", "rivers", "segments"):
        container = geom_data.get(key)
        items = container.values() if isinstance(container, dict) else (container or [])
        for entry in items:
            if not isinstance(entry, dict):
                continue
            raw_nodes = entry.get("node_ids") or entry.get("nodes") or entry.get("geometry") or []
            coords = []
            for item in raw_nodes:
                if isinstance(item, int) and item in node_lookup:
                    coords.append((item, *node_lookup[item]))
                elif isinstance(item, dict) and "lat" in item:
                    lon = item.get("lon", item.get("lng"))
                    if lon is not None:
                        coords.append((item.get("id"), float(item["lat"]), float(lon)))
            if len(coords) >= 2:
                chains.append(coords)
    return chains


def compute_osm_distance_km(node_a, src_a, node_b, src_b, chains):
    id_a = node_a.get("osm_node_id")
    id_b = node_b.get("osm_node_id")

    for coords in chains:
        id_to_idx = {nid: idx for idx, (nid, _, _) in enumerate(coords) if nid is not None}
        idx_a = id_to_idx.get(id_a)
        idx_b = id_to_idx.get(id_b)

        if idx_a is None:
            best = min(
                ((haversine_km(src_a.lat, src_a.lng, lat, lon), i) for i, (_, lat, lon) in enumerate(coords)),
                default=(999.0, None),
            )
            if best[0] <= 1.0:
                idx_a = best[1]

        if idx_b is None:
            best = min(
                ((haversine_km(src_b.lat, src_b.lng, lat, lon), i) for i, (_, lat, lon) in enumerate(coords)),
                default=(999.0, None),
            )
            if best[0] <= 1.0:
                idx_b = best[1]

        if idx_a is not None and idx_b is not None and idx_a != idx_b:
            lo, hi = (idx_a, idx_b) if idx_a < idx_b else (idx_b, idx_a)
            total = 0.0
            for i in range(lo, hi):
                _, lat1, lon1 = coords[i]
                _, lat2, lon2 = coords[i + 1]
                total += haversine_km(lat1, lon1, lat2, lon2)
            if total > 0:
                return round(total, 3)

    direct = haversine_km(src_a.lat, src_a.lng, src_b.lat, src_b.lng)
    return round(max(direct, 0.01), 3)


def import_river_edges():
    geom_data = json.loads((NYATA_DIR / "osm_river_geometry.json").read_text(encoding="utf-8"))
    titik_data = json.loads((NYATA_DIR / "titik_pantau.json").read_text(encoding="utf-8"))
    chains = collect_chains(geom_data)

    sources_by_name = {
        s.nama.strip(): s
        for s in WaterSource.query.filter_by(is_simulated=False).all()
    }
    nodes_by_key = {}
    for item in titik_data.get("verified_osm_nodes", []):
        k = (item.get("key") or "").strip()
        nama = (item.get("name") or item.get("nama") or "").strip()
        if k and nama in sources_by_name:
            nodes_by_key[k] = (item, sources_by_name[nama])

    for src_key, dst_key in CORRIDOR_EDGES:
        if src_key not in nodes_by_key or dst_key not in nodes_by_key:
            raise RuntimeError(f"Simpul {src_key} atau {dst_key} tidak ditemukan di water_sources.")

        node_a, src_a = nodes_by_key[src_key]
        node_b, src_b = nodes_by_key[dst_key]
        jarak_km = compute_osm_distance_km(node_a, src_a, node_b, src_b, chains)

        edge = RiverEdge.query.filter_by(
            dari_source_id=src_a.id, ke_source_id=src_b.id
        ).first()
        if edge:
            edge.jarak_km = jarak_km
            edge.sumber_jarak = "geometri_osm"
            edge.terverifikasi = True
        else:
            db.session.add(
                RiverEdge(
                    dari_source_id=src_a.id,
                    ke_source_id=src_b.id,
                    jarak_km=jarak_km,
                    sumber_jarak="geometri_osm",
                    terverifikasi=True,
                )
            )
        print(f"Tersimpan: {src_a.nama} -> {src_b.nama} ({jarak_km} km)")

    db.session.commit()
    print(f"Selesai! Total relasi river_edges: {RiverEdge.query.count()}")


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        import_river_edges()
