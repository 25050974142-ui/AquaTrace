import json
import math
import re
from functools import lru_cache
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from app import db
from app.ds.graph import Graph
from app.models import RiverEdge, WaterSource


@lru_cache(maxsize=1)
def _river_geometry_by_node_pair():
    snapshot_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "nyata"
        / "osm_river_geometry.json"
    )
    with snapshot_path.open(encoding="utf-8") as snapshot_file:
        snapshot = json.load(snapshot_file)

    source_nodes = {
        source["key"]: int(source["osm_node_id"])
        for source in snapshot["sources"]
    }
    nodes = {
        int(node["id"]): [float(node["lat"]), float(node["lon"])]
        for node in snapshot["osm_nodes"]
        if "id" in node and "lat" in node and "lon" in node
    }
    ways = {
        str(way["id"]): way["nodes"]
        for way in snapshot["osm_ways"]
        if "id" in way and way.get("nodes")
    }
    geometries = {}

    for edge in snapshot["edges"]:
        start_node = source_nodes.get(edge["from"])
        end_node = source_nodes.get(edge["to"])
        if start_node is None or end_node is None:
            continue

        route_nodes = [start_node]
        current_node = start_node
        for reference in edge.get("referensi", []):
            match = re.search(r"/way/(\d+)", reference)
            way_nodes = ways.get(match.group(1)) if match else None
            if not way_nodes:
                route_nodes = []
                break
            if way_nodes[0] == current_node:
                oriented_nodes = way_nodes
            elif way_nodes[-1] == current_node:
                oriented_nodes = list(reversed(way_nodes))
            else:
                route_nodes = []
                break
            route_nodes.extend(oriented_nodes[1:])
            current_node = oriented_nodes[-1]

        if not route_nodes or current_node != end_node:
            continue
        if any(node_id not in nodes for node_id in route_nodes):
            continue
        geometries[(start_node, end_node)] = [
            nodes[node_id] for node_id in route_nodes
        ]

    return geometries


def river_geometry_for_sources(source_from, source_to):
    """Return OSM river coordinates for a source pair when a verified path exists."""
    node_reference = re.compile(r"(?:openstreetmap\.org/)?node/(\d+)")
    from_node_ids = sorted(
        int(match)
        for match in node_reference.findall(source_from.referensi or "")
    )
    to_node_ids = sorted(
        int(match)
        for match in node_reference.findall(source_to.referensi or "")
    )
    geometries = _river_geometry_by_node_pair()
    for from_node_id in from_node_ids:
        for to_node_id in to_node_ids:
            geometry = geometries.get((from_node_id, to_node_id))
            if geometry is not None:
                return geometry
    return None


def build_source_graph():
    """Build the directed weighted graph from persisted sources and edges."""
    graph = Graph()
    verified_source_ids = [
        source_id
        for (source_id,) in db.session.query(WaterSource.id)
        .filter_by(status_verifikasi="terverifikasi")
        .order_by(WaterSource.id)
    ]
    for source_id in verified_source_ids:
        graph.add_node(source_id)
    for edge in (
        RiverEdge.query.filter(
            RiverEdge.dari_source_id.in_(verified_source_ids),
            RiverEdge.ke_source_id.in_(verified_source_ids),
        )
        .order_by(RiverEdge.id)
        .all()
    ):
        graph.add_edge(edge.dari_source_id, edge.ke_source_id, edge.jarak_km)
    return graph


def _route_to(target, previous):
    route = []
    current = target
    while current is not None:
        route.append(current)
        current = previous.get(current)
    route.reverse()
    return route


def trace_downstream(source_id):
    """Return all reachable downstream sources ordered by shortest km distance."""
    source = WaterSource.query.filter_by(
        id=source_id, status_verifikasi="terverifikasi"
    ).first()
    if source is None:
        raise LookupError("Sumber air tidak ditemukan.")
    graph = build_source_graph()
    distances, previous = graph.dijkstra(source_id)
    reachable = graph.bfs(source_id)
    impacted = []
    for target_id in reachable:
        if target_id == source_id:
            continue
        target = db.session.get(WaterSource, target_id)
        impacted.append(
            {
                "source": target,
                "distance_km": distances[target_id],
                "route": _route_to(target_id, previous),
            }
        )
    impacted.sort(key=lambda item: (item["distance_km"], item["source"].id))
    return impacted


def upstream_pollution_impacts():
    """Map each downstream source to upstream warning/unsafe sources reaching it."""
    sources = (
        WaterSource.query.filter_by(status_verifikasi="terverifikasi")
        .order_by(WaterSource.id)
        .all()
    )
    sources_by_id = {source.id: source for source in sources}
    graph = build_source_graph()
    impacts = {}

    for upstream in sources:
        if upstream.status_terakhir not in {"WASPADA", "TIDAK_LAYAK"}:
            continue
        distances, previous = graph.dijkstra(upstream.id)
        for target_id in graph.bfs(upstream.id)[1:]:
            target = sources_by_id.get(target_id)
            if target is None:
                continue
            impacts.setdefault(target_id, []).append(
                {
                    "source": upstream,
                    "status": upstream.status_terakhir,
                    "distance_km": distances[target_id],
                    "route": _route_to(target_id, previous),
                }
            )

    for items in impacts.values():
        items.sort(key=lambda item: (item["distance_km"], item["source"].id))
    return impacts


def nearest_clean_source(source_id):
    """Find the reachable lab-clean source with minimum Dijkstra distance."""
    source = WaterSource.query.filter_by(
        id=source_id, status_verifikasi="terverifikasi"
    ).first()
    if source is None:
        raise LookupError("Sumber air tidak ditemukan.")
    graph = build_source_graph()
    distances, previous = graph.dijkstra(source_id)
    candidates = []
    for candidate_id, distance in distances.items():
        if candidate_id == source_id or not math.isfinite(distance):
            continue
        candidate = db.session.get(WaterSource, candidate_id)
        if candidate is not None and candidate.status_terakhir == "BERSIH":
            candidates.append((distance, candidate.id, candidate))
    if not candidates:
        return None
    distance, _, candidate = min(candidates, key=lambda item: (item[0], item[1]))
    route = _route_to(candidate.id, previous)
    return {
        "source": candidate,
        "distance_km": distance,
        "route": route,
        "route_sources": [db.session.get(WaterSource, item) for item in route],
    }


def add_river_edge(source_id, target_id, distance_km):
    """Validate and persist one directed weighted edge."""
    try:
        distance = float(distance_km)
    except (TypeError, ValueError) as error:
        raise ValueError("Jarak harus berupa angka positif.") from error
    if not math.isfinite(distance) or distance <= 0:
        raise ValueError("Jarak harus berupa angka positif.")
    if source_id == target_id:
        raise ValueError("Edge ke diri sendiri tidak diizinkan.")
    source = WaterSource.query.filter_by(
        id=source_id, status_verifikasi="terverifikasi"
    ).first()
    if source is None:
        raise ValueError("Sumber asal tidak ditemukan.")
    target = WaterSource.query.filter_by(
        id=target_id, status_verifikasi="terverifikasi"
    ).first()
    if target is None:
        raise ValueError("Sumber tujuan tidak ditemukan.")
    if RiverEdge.query.filter_by(
        dari_source_id=source_id, ke_source_id=target_id
    ).first():
        raise ValueError("Edge dengan arah tersebut sudah ada.")
    edge = RiverEdge(
        dari_source_id=source_id,
        ke_source_id=target_id,
        jarak_km=distance,
    )
    db.session.add(edge)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise ValueError("Edge tidak valid atau sudah ada.") from error
    return edge


def remove_river_edge(edge_id):
    """Delete an edge by id; return None if it does not exist."""
    edge = db.session.get(RiverEdge, edge_id)
    if edge is None:
        return None
    db.session.delete(edge)
    db.session.commit()
    return edge


def network_snapshot():
    """Return database-backed node and edge rows for simple graph pages."""
    sources = (
        WaterSource.query.filter_by(status_verifikasi="terverifikasi")
        .order_by(WaterSource.id)
        .all()
    )
    source_ids = [source.id for source in sources]
    edges = (
        RiverEdge.query.filter(
            RiverEdge.dari_source_id.in_(source_ids),
            RiverEdge.ke_source_id.in_(source_ids),
        )
        .order_by(RiverEdge.id)
        .all()
    )
    return sources, edges
