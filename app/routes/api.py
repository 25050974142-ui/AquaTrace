import json
import time
from datetime import date
from gevent import sleep as gevent_sleep

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    g,
    jsonify,
    request,
    session,
    stream_with_context,
    url_for,
)

from app import db
from app.ds.linked_list import LinkedList
from app.models import LabActivityLog, RiverEdge, Sample, TestResult, WaterSource
from app.routes.auth import role_required
from app.services.antrean import build_sample_queue, queue_position
from app.services.diagnosis import (
    build_decision_tree,
    build_diagnosis_trail,
    evaluate_measurements,
    get_active_thresholds,
)
from app.services.jaringan import (
    build_source_graph,
    nearest_clean_source,
    river_geometry_for_sources,
    trace_downstream,
    upstream_pollution_impacts,
)
from app.services.hasil import REVIEW_STATUS_LABELS, warga_can_view_result
from app.services.ika import build_ika_analytics
from app.services.riwayat import build_source_history
from app.services.undo import action_label, build_undo_stack
from app.services.wilayah import region_dashboard_data

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _response(data, operation, time_complexity, space_complexity):
    return jsonify(
        {
            "data": data,
            "last_operation": operation,
            "complexity": {
                "time": time_complexity,
                "space": space_complexity,
            },
        }
    )


@api_bp.get("/analytics/trends")
def ika_analytics():
    period = request.args.get("period", "weekly")
    try:
        start_raw = request.args.get("start_date", "").strip()
        end_raw = request.args.get("end_date", "").strip()
        start_date = date.fromisoformat(start_raw) if start_raw else None
        end_date = date.fromisoformat(end_raw) if end_raw else None
        raw_region_id = request.args.get("region_id", "").strip()
        region_id = int(raw_region_id) if raw_region_id else None
        data = build_ika_analytics(
            start_date=start_date,
            end_date=end_date,
            period=period,
            region_id=region_id,
        )
    except (ValueError, LookupError) as error:
        return jsonify({"error": str(error)}), 422
    return _response(
        data,
        f"IKA {period} -> {data['result_count']} hasil",
        "O(n)",
        "O(n)",
    )


def _sample_item(sample, position=None):
    return {
        "id": sample.id,
        "source_id": sample.source_id,
        "source_name": sample.source.nama,
        "priority": bool(sample.prioritas),
        "origin": sample.asal,
        "status": sample.status,
        "created_at": sample.created_at.isoformat(),
        "position": position,
    }


def _lab_queue_snapshot():
    lanes = build_sample_queue().display()
    priority = [
        _sample_item(sample, index)
        for index, sample in enumerate(lanes["priority"], start=1)
    ]
    regular = [
        _sample_item(sample, len(priority) + index)
        for index, sample in enumerate(lanes["regular"], start=1)
    ]
    combined = priority + regular
    return {
        "priority": priority,
        "regular": regular,
        "front": combined[0] if combined else None,
        "rear": combined[-1] if combined else None,
        "size": len(combined),
    }


def _event_stream(snapshot_builder):
    interval = float(current_app.config.get("SSE_POLL_INTERVAL_SECONDS", 15))
    once = request.args.get("once") == "1"

    @stream_with_context
    def generate():
        previous = None
        last_heartbeat = time.monotonic()
        while True:
            snapshot = snapshot_builder()
            encoded = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
            db.session.remove()
            now = time.monotonic()
            if encoded != previous:
                yield f"event: update\ndata: {encoded}\n\n"
                previous = encoded
                last_heartbeat = now
            elif now - last_heartbeat >= 15:
                yield ": keep-alive\n\n"
                last_heartbeat = now
            if once:
                break
            gevent_sleep(interval)

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@api_bp.get("/queue")
@role_required("warga", "petugas_lab", "admin")
def queue_visualization():
    queue = build_sample_queue()
    lanes = queue.display()
    if g.user.role == "warga":
        own_ids = {
            sample.id
            for sample in Sample.query.filter_by(
                diajukan_oleh=g.user.id, status="menunggu"
            ).all()
        }
        all_items = lanes["priority"] + lanes["regular"]
        items = [
            _sample_item(sample, position=index)
            for index, sample in enumerate(all_items, start=1)
            if sample.id in own_ids
        ]
        own_priority = [item for item in items if item["priority"]]
        own_regular = [item for item in items if not item["priority"]]
        data = {
            "priority": own_priority,
            "regular": own_regular,
            "front": items[0] if items else None,
            "rear": items[-1] if items else None,
            "size": len(items),
        }
    else:
        priority = [_sample_item(sample) for sample in lanes["priority"]]
        regular = [_sample_item(sample) for sample in lanes["regular"]]
        data = {
            "priority": priority,
            "regular": regular,
            "front": priority[0] if priority else (regular[0] if regular else None),
            "rear": regular[-1] if regular else (priority[-1] if priority else None),
            "size": queue.size(),
        }
    return _response(
        data,
        f"PriorityAwareQueue dari DB -> {data['size']} sampel tampil",
        "O(n)",
        "O(n)",
    )


@api_bp.get("/warga/samples/<int:sample_id>/status")
@role_required("warga")
def warga_sample_status(sample_id):
    sample = Sample.query.filter_by(
        id=sample_id, diajukan_oleh=g.user.id
    ).first_or_404()
    latest_activity = (
        LabActivityLog.query.filter_by(sample_id=sample.id)
        .order_by(LabActivityLog.created_at.desc(), LabActivityLog.id.desc())
        .first()
    )
    activities = (
        LabActivityLog.query.filter_by(sample_id=sample.id)
        .order_by(LabActivityLog.created_at, LabActivityLog.id)
        .all()
    )
    result = TestResult.query.filter_by(sample_id=sample.id).first()
    timestamps = [sample.created_at]
    if latest_activity is not None:
        timestamps.append(latest_activity.created_at)
    if result is not None:
        timestamps.append(result.created_at)
    payload = {
        "id": sample.id,
        "status": sample.status,
        "status_label": {
            "menunggu": "Menunggu pemeriksaan",
            "diproses": "Sedang diperiksa",
            "selesai": "Pemeriksaan selesai",
        }[sample.status],
        "updated_at": max(timestamps).isoformat(),
        "timeline": [
            {
                "label": "Pengajuan dikirim",
                "at": sample.created_at.isoformat(),
                "summary": "Pengajuan sampel diterima AquaTrace.",
            },
            *[
                {
                    "label": {
                        "pemeriksaan_dimulai": "Pemeriksaan dimulai",
                        "hasil_disimpan": "Hasil pemeriksaan dicatat",
                        "hasil_diteliti": "Hasil ditelaah",
                        "hasil_dikoreksi": "Hasil dikoreksi dan menunggu telaah ulang",
                        "hasil_dihapus": "Hasil dihapus; sampel kembali ke antrean",
                        "hasil_diurungkan": "Hasil diurungkan; sampel kembali ke antrean",
                    }.get(activity.event_type, "Pembaruan pengajuan"),
                    "at": activity.created_at.isoformat(),
                    "summary": activity.summary,
                }
                for activity in activities
                if activity.event_type != "sampel_diajukan"
            ],
        ],
        "queue_position": (
            queue_position(sample.id) if sample.status == "menunggu" else None
        ),
        "result": (
            {
                "id": result.id,
                "review_status": result.review_status,
                "review_status_label": REVIEW_STATUS_LABELS.get(
                    result.review_status, "Status telaah belum diketahui"
                ),
                "review_note": result.review_note,
                "url": url_for("warga.hasil_detail", result_id=result.id),
            }
            if result is not None
            else None
        ),
    }
    return jsonify({"data": payload})


@api_bp.get("/stack")
@role_required("petugas_lab", "admin")
def stack_visualization():
    stack = build_undo_stack(g.user.id)
    items = [
        {
            "id": action.id,
            "action": action.aksi,
            "action_label": action_label(action.aksi),
            "payload": action.payload_json,
            "created_at": action.created_at.isoformat(),
        }
        for action in stack.to_list()
    ]
    return _response(
        {"items": items, "top": items[0] if items else None, "size": len(items)},
        f"UndoStack per user -> {len(items)} aksi",
        "O(n)",
        "O(n)",
    )


@api_bp.get("/stack/diagnosis/<int:sample_id>")
@role_required("petugas_lab", "admin")
def diagnosis_stack_visualization(sample_id):
    sample = db.session.get(Sample, sample_id)
    if sample is None:
        abort(404)
    measurements = session.get(f"diagnosis:{sample.id}", {})
    stack = build_diagnosis_trail(measurements)
    items = stack.to_list()
    return _response(
        {
            "items": items,
            "top": items[0] if items else None,
            "size": len(items),
        },
        f"DiagnosisTrail -> {len(items)} pengukuran",
        "O(n)",
        "O(n)",
    )


@api_bp.get("/linked-list/<int:source_id>")
@role_required("warga", "petugas_lab", "admin")
def linked_list_visualization(source_id):
    source = db.session.get(WaterSource, source_id)
    if source is None or (
        g.user.role == "warga"
        and source.status_verifikasi != "terverifikasi"
        and source.dibuat_oleh != g.user.id
    ):
        abort(404)
    history = build_source_history(source_id)
    if g.user.role == "warga":
        visible_history = LinkedList(id_getter=lambda result: result.id)
        for result in history.traverse():
            if warga_can_view_result(result, g.user.id):
                visible_history.insert_tail(result)
        history = visible_history
    entries = history.traverse()
    search_id = request.args.get("search")
    found = None
    operation = f"traverse() -> {len(entries)} hasil"
    complexity = "O(n)"
    if search_id is not None:
        try:
            target_id = int(search_id)
        except ValueError:
            return jsonify({"error": "Parameter search harus integer."}), 422
        result = history.search(target_id)
        found = result.id if result else None
        operation = f"search({target_id}) -> {'ditemukan' if result else 'tidak ditemukan'}"
        complexity = "O(n)"
    data = {
        "source": {"id": source.id, "name": source.nama},
        "head": entries[0].id if entries else None,
        "tail": entries[-1].id if entries else None,
        "length": history.length(),
        "searched_id": found,
        "entries": [
            {
                "id": result.id,
                "ph": result.ph,
                "kekeruhan_ntu": result.kekeruhan_ntu,
                "tds_mgl": result.tds_mgl,
                "sisa_klorin_mgl": result.sisa_klorin_mgl,
                "status": result.vonis,
                "status_label": (
                    result.vonis
                    or (
                        "Belum diklasifikasikan"
                        if result.sumber_data == "publikasi"
                        else "Belum ada data"
                    )
                ),
                "review_status": result.review_status,
                "review_status_label": REVIEW_STATUS_LABELS.get(
                    result.review_status, result.review_status
                ),
                "source_data": result.sumber_data,
                "is_simulated": result.sumber_data in {"simulasi", "sensor_demo"},
                "reference": result.referensi,
                "sample_date": (
                    result.tanggal_pengambilan.isoformat()
                    if result.tanggal_pengambilan
                    else None
                ),
                "created_at": result.created_at.isoformat(),
                "jejak": result.jejak_keputusan,
            }
            for result in entries
        ],
    }
    return _response(data, operation, complexity, "O(n)")


def _decision_node(node):
    if node.verdict is not None:
        return {
            "type": "verdict",
            "verdict": node.verdict,
            "message": node.message or node.verdict,
        }
    return {
        "type": "condition",
        "feature": node.feature,
        "operator": node.operator,
        "threshold": node.threshold,
        "true": _decision_node(node.when_true),
        "false": _decision_node(node.when_false),
    }


@api_bp.get("/tree/decision")
@role_required("petugas_lab", "admin")
def decision_tree_visualization():
    decision_tree = build_decision_tree()
    active = get_active_thresholds()
    data = {
        "root": _decision_node(decision_tree.root),
        "thresholds": {
            "ph_min": active["PH_MIN"],
            "ph_max": active["PH_MAX"],
            "kekeruhan_max_ntu": active["KEKERUHAN_MAX_NTU"],
            "tds_max_mgl": active["TDS_MAX_MGL"],
            "sisa_klorin_min_mgl": active["SISA_KLORIN_MIN_MGL"],
            "sisa_klorin_max_mgl": active["SISA_KLORIN_MAX_MGL"],
            "is_example": active["IS_EXAMPLE"],
            "regulation_source": active["REGULATION_SOURCE"],
        },
        "evaluation": None,
    }
    fields = ("ph", "kekeruhan_ntu", "tds_mgl", "sisa_klorin_mgl")
    present = [field in request.args for field in fields]
    operation = "build_decision_tree() dari konfigurasi ambang aktif"
    if any(present) and not all(present):
        return jsonify({"error": "Kirim semua empat parameter pengukuran bersama-sama."}), 422
    if all(present):
        try:
            measurements = {field: float(request.args[field]) for field in fields}
            verdict, trace = evaluate_measurements(measurements)
        except (ValueError, KeyError) as error:
            return jsonify({"error": str(error)}), 422
        data["evaluation"] = {"verdict": verdict, "trace": trace}
        operation = f"evaluate(data) -> {verdict}"
    return _response(data, operation, "O(h)", "O(h)")


@api_bp.get("/tree/regions")
@role_required("admin")
def region_tree_visualization():
    tree, contaminated = region_dashboard_data()
    return _response(
        {"root": tree, "contaminated_sources": contaminated},
        f"hitung_tercemar(root) -> {contaminated} sumber",
        "O(V)",
        "O(V)",
    )


def _graph_data(
    highlight_nodes=None,
    highlight_edges=None,
    result=None,
    *,
    include_unvalidated=False,
    public_links=False,
    exclude_osm=False,
):
    sources_query = WaterSource.query.filter_by(status_verifikasi="terverifikasi")
    if exclude_osm:
        sources_query = sources_query.filter(WaterSource.sumber_data != "osm")
    sources = sources_query.order_by(WaterSource.id).all()
    source_ids = [source.id for source in sources]
    sources_by_id = {source.id: source for source in sources}
    edges = (
        RiverEdge.query.filter(
            RiverEdge.dari_source_id.in_(source_ids),
            RiverEdge.ke_source_id.in_(source_ids),
        )
        .order_by(RiverEdge.id)
        .all()
    )
    latest_results = {}
    results_query = TestResult.query.join(WaterSource).filter(
        WaterSource.status_verifikasi == "terverifikasi"
    )
    if not include_unvalidated:
        results_query = results_query.filter(
            TestResult.review_status.in_(
                ("tervalidasi_internal", "tidak_perlu_telaah")
            )
        )
    for test_result in results_query.order_by(
        TestResult.created_at.desc(), TestResult.id.desc()
    ).all():
        latest_results.setdefault(test_result.source_id, test_result)

    def source_status(source):
        test_result = latest_results.get(source.id)
        if test_result is not None:
            return (
                test_result.vonis,
                test_result.vonis or "Belum diklasifikasikan",
            )
        return None, "Belum ada data"

    def source_filter_status(source):
        test_result = latest_results.get(source.id)
        if test_result is None:
            return "belum_diuji" if source.is_simulated else "belum_ada"
        return test_result.vonis or "belum_diklasifikasikan"

    statuses = {source.id: source_status(source) for source in sources}
    return {
        "nodes": [
            {
                "id": source.id,
                "name": source.nama,
                "type": source.tipe.replace("_", " ").title(),
                "status": statuses[source.id][0],
                "status_label": statuses[source.id][1],
                "filter_status": source_filter_status(source),
                "has_test_result": source.id in latest_results,
                "review_status": (
                    latest_results[source.id].review_status
                    if source.id in latest_results
                    else None
                ),
                "review_status_label": (
                    REVIEW_STATUS_LABELS.get(
                        latest_results[source.id].review_status,
                        latest_results[source.id].review_status,
                    )
                    if source.id in latest_results
                    else None
                ),
                "source_data": source.sumber_data,
                "is_simulated": source.is_simulated,
                "reference": source.referensi,
                "lat": source.lat,
                "lng": source.lng,
                "region_name": source.region.nama if source.region else None,
                "source_url": (
                    url_for(
                        "pages.publik",
                        q=source.nama,
                        _anchor=f"public-source-{source.id}",
                    )
                    if public_links
                    else url_for("warga.riwayat_sumber", source_id=source.id)
                ),
                "result_url": (
                    url_for(
                        "warga.hasil_detail",
                        result_id=latest_results[source.id].id,
                    )
                    if source.id in latest_results and not public_links
                    else None
                ),
                "photo_url": (
                    url_for("static", filename=source.foto_path)
                    if source.foto_path
                    else None
                ),
                "ph": (
                    latest_results[source.id].ph
                    if source.id in latest_results
                    else None
                ),
                "kekeruhan_ntu": (
                    latest_results[source.id].kekeruhan_ntu
                    if source.id in latest_results
                    else None
                ),
                "tds_mgl": (
                    latest_results[source.id].tds_mgl
                    if source.id in latest_results
                    else None
                ),
                "sisa_klorin_mgl": (
                    latest_results[source.id].sisa_klorin_mgl
                    if source.id in latest_results
                    else None
                ),
                "measured_at": (
                    latest_results[source.id].created_at.isoformat()
                    if source.id in latest_results
                    else None
                ),
            }
            for source in sources
        ],
        "edges": [
            {
                "id": edge.id,
                "from": edge.dari_source_id,
                "to": edge.ke_source_id,
                "distance_km": edge.jarak_km,
                "distance_source": edge.sumber_jarak,
                "verified": edge.terverifikasi,
                "geometry": river_geometry_for_sources(
                    sources_by_id[edge.dari_source_id],
                    sources_by_id[edge.ke_source_id],
                ),
            }
            for edge in edges
        ],
        "highlight_nodes": highlight_nodes or [],
        "highlight_edges": highlight_edges or [],
        "result": result,
    }


def _route_edges(route):
    return [
        {"from": route[index], "to": route[index + 1]}
        for index in range(len(route) - 1)
    ]


@api_bp.get("/graph")
@role_required("warga", "petugas_lab", "admin")
def graph_visualization():
    data = _graph_data(
        include_unvalidated=g.user.role != "warga",
        exclude_osm=request.args.get("exclude_osm") == "1",
    )
    return _response(
        data,
        f"build_source_graph() -> {len(data['nodes'])} node, {len(data['edges'])} edge",
        "O(V+E)",
        "O(V+E)",
    )


@api_bp.get("/graph/trace/<int:source_id>")
@role_required("petugas_lab", "admin")
def graph_trace_visualization(source_id):
    try:
        impacted = trace_downstream(source_id)
    except LookupError:
        abort(404)
    routes = [item["route"] for item in impacted]
    highlighted_nodes = sorted(
        {node for route in routes for node in route}
    )
    highlighted_edges = []
    seen_edges = set()
    for route in routes:
        for edge in _route_edges(route):
            key = (edge["from"], edge["to"])
            if key not in seen_edges:
                seen_edges.add(key)
                highlighted_edges.append(edge)
    data = _graph_data(
        highlighted_nodes,
        highlighted_edges,
        {
            "impacted": [
                {
                    "id": item["source"].id,
                    "name": item["source"].nama,
                    "distance_km": item["distance_km"],
                    "route": item["route"],
                    "status": item["source"].status_terakhir,
                }
                for item in impacted
            ]
        },
        include_unvalidated=True,
    )
    return _response(
        data,
        f"bfs()+dijkstra({source_id}) -> {len(impacted)} sumber hilir",
        "O((V+E) log V)",
        "O(V+E)",
    )


@api_bp.get("/graph/nearest/<int:source_id>")
@role_required("warga", "petugas_lab", "admin")
def graph_nearest_visualization(source_id):
    try:
        nearest = nearest_clean_source(source_id)
    except LookupError:
        abort(404)
    route = nearest["route"] if nearest else []
    result = (
        {
            "id": nearest["source"].id,
            "name": nearest["source"].nama,
            "distance_km": nearest["distance_km"],
            "route": route,
        }
        if nearest
        else None
    )
    data = _graph_data(
        route,
        _route_edges(route),
        result,
        include_unvalidated=g.user.role != "warga",
    )
    return _response(
        data,
        f"dijkstra({source_id}) -> {nearest['source'].nama if nearest else 'tidak ada jalur'}",
        "O((V+E) log V)",
        "O(V+E)",
    )


@api_bp.get("/public/graph")
def public_graph_visualization():
    data = _graph_data(public_links=True)
    impacts = upstream_pollution_impacts()
    nodes = {node["id"]: node for node in data["nodes"]}
    warning_edges = {}
    severity = {"WASPADA": 1, "TIDAK_LAYAK": 2}
    for target_id, items in impacts.items():
        target = nodes.get(target_id)
        if target is None:
            continue
        target["potential_impacts"] = [
            {
                "upstream_source_id": item["source"].id,
                "upstream_source_name": item["source"].nama,
                "status": item["status"],
                "distance_km": item["distance_km"],
                "route": item["route"],
            }
            for item in items
        ]
        for item in items:
            route = item["route"]
            for index in range(len(route) - 1):
                key = (route[index], route[index + 1])
                previous = warning_edges.get(key)
                if previous is None or severity[item["status"]] > severity[previous]:
                    warning_edges[key] = item["status"]
    for edge in data["edges"]:
        edge["warning_status"] = warning_edges.get((edge["from"], edge["to"]))
        edge["potential_impact"] = edge["warning_status"] is not None
    return _response(
        data,
        f"public graph -> {len(data['nodes'])} sumber, {len(data['edges'])} edge",
        "O(V+E)",
        "O(V+E)",
    )


@api_bp.get("/public/pollution-impact/<int:source_id>")
def public_pollution_impact(source_id):
    source = db.session.get(WaterSource, source_id)
    if source is None or source.status_verifikasi != "terverifikasi":
        abort(404)
    impacts = upstream_pollution_impacts().get(source_id, [])
    data = {
        "source": {"id": source.id, "name": source.nama},
        "potential_impacts": [
            {
                "upstream_source_id": item["source"].id,
                "upstream_source_name": item["source"].nama,
                "status": item["status"],
                "distance_km": item["distance_km"],
                "route": item["route"],
            }
            for item in impacts
        ],
    }
    return _response(
        data,
        f"upstream_pollution_impacts({source_id}) -> {len(impacts)} peringatan",
        "O(H(V+E) log V)",
        "O(V+E)",
    )


@api_bp.get("/stream/lab-queue")
@role_required("petugas_lab", "admin")
def lab_queue_stream():
    return _event_stream(_lab_queue_snapshot)
