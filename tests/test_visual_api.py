import json
import re

import pytest

from app import create_app, db
from tests.factories import seed_database


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "visual-api-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'visual-api.db'}",
        }
    )
    with application.app_context():
        db.create_all()
        seed_database()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def _login(client, email):
    page = client.get("/login")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)
    ).group(1)
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": "test-only-password",
        },
    )


def _assert_envelope(response):
    assert response.status_code == 200
    payload = response.json
    assert "data" in payload
    assert isinstance(payload["last_operation"], str)
    assert payload["complexity"]["time"]
    assert payload["complexity"]["space"]
    return payload["data"]


def test_visual_apis_require_authentication_except_public_read_only_data(app):
    client = app.test_client()
    assert client.get("/api/graph").status_code == 302
    assert client.get("/api/stack").status_code == 302
    public = client.get("/api/public/graph")
    assert public.status_code == 200
    assert "last_operation" in public.json
    assert "email" not in public.get_data(as_text=True)
    for path in (
        "/api/public/telemetry/latest",
        "/api/telemetry/latest",
        "/api/public/iot-snapshot",
        "/api/stream/iot",
        "/api/iot/ingest",
        "/admin/telemetri/perangkat",
        "/petugas/telemetri",
        "/publik/telemetri",
    ):
        assert client.get(path).status_code == 404


def test_public_graph_exposes_leaflet_coordinates_and_directed_river_edges(app):
    client = app.test_client()
    graph = client.get("/api/public/graph")
    assert graph.status_code == 200
    data = graph.json["data"]
    nodes = {node["id"]: node for node in data["nodes"]}

    located_nodes = [
        node for node in data["nodes"]
        if node["lat"] is not None and node["lng"] is not None
    ]
    assert located_nodes
    assert all("region_name" in node for node in located_nodes)
    assert all(
        not node.get("potential_impacts")
        or all("upstream_source_name" in item for item in node["potential_impacts"])
        for node in data["nodes"]
    )
    assert data["edges"]
    assert all(
        {"from", "to", "warning_status", "potential_impact"} <= edge.keys()
        and edge["from"] in nodes
        and edge["to"] in nodes
        for edge in data["edges"]
    )
    river_edge = next(
        edge for edge in data["edges"] if edge["geometry"] is not None
    )
    path = river_edge["geometry"]
    assert len(path) > 2
    assert path[0] == [nodes[river_edge["from"]]["lat"], nodes[river_edge["from"]]["lng"]]
    assert path[-1] == [nodes[river_edge["to"]]["lat"], nodes[river_edge["to"]]["lng"]]
    assert any(
        nodes[edge["from"]]["lat"] is not None
        and nodes[edge["to"]]["lat"] is not None
        for edge in data["edges"]
    )


def test_lab_queue_sse_once_returns_one_event_without_hanging(app):
    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    queue_response = client.get("/api/stream/lab-queue?once=1", buffered=True)
    assert queue_response.status_code == 200
    assert queue_response.mimetype == "text/event-stream"
    queue_lines = queue_response.get_data(as_text=True).splitlines()
    assert queue_lines[0] == "event: update"
    queue_snapshot = json.loads(queue_lines[1].removeprefix("data: "))
    assert {"priority", "regular", "front", "rear", "size"} <= queue_snapshot.keys()


def test_resident_api_access_and_staff_admin_boundaries(app):
    client = app.test_client()
    assert _login(client, "warga@example.test").status_code == 302

    for path in (
        "/api/queue",
        "/api/linked-list/7",
        "/api/graph",
        "/api/graph/nearest/1",
    ):
        _assert_envelope(client.get(path))
    for path in (
        "/api/telemetry/latest",
        "/api/telemetry/queue",
        "/api/telemetry/series/1",
        "/api/public/telemetry/series/99999",
    ):
        assert client.get(path).status_code == 404

    for path in (
        "/api/stack",
        "/api/tree/decision",
        "/api/tree/regions",
        "/api/graph/trace/1",
    ):
        assert client.get(path).status_code == 403

def test_staff_and_admin_visualization_endpoints_include_real_dsa_data(app):
    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302

    queue = _assert_envelope(client.get("/api/queue"))
    assert queue["size"] == len(queue["priority"]) + len(queue["regular"])
    stack = _assert_envelope(client.get("/api/stack"))
    assert stack["size"] == len(stack["items"])
    history = _assert_envelope(client.get("/api/linked-list/7"))
    assert history["length"] == len(history["entries"])
    decision = _assert_envelope(
        client.get(
            "/api/tree/decision?ph=7&kekeruhan_ntu=1&tds_mgl=100&sisa_klorin_mgl=0.3"
        )
    )
    assert decision["evaluation"]["verdict"] == "BERSIH"
    assert decision["thresholds"]["is_example"] is True
    _assert_envelope(client.get("/api/graph/trace/1"))
    client.post("/logout", data={"csrf_token": _csrf(client)})
    assert _login(client, "admin@example.test").status_code == 302
    regions = _assert_envelope(client.get("/api/tree/regions"))
    assert regions["root"]["type"] == "root"
    assert "jumlah_tercemar" in regions["root"]


def test_api_validation_missing_records_and_history_search(app):
    client = app.test_client()
    assert _login(client, "petugas@example.test").status_code == 302
    assert client.get("/api/linked-list/99999").status_code == 404
    assert client.get("/api/linked-list/7?search=not-an-id").status_code == 422
    assert client.get("/api/graph/trace/99999").status_code == 404
    assert client.get("/api/tree/decision?ph=7").status_code == 422


def _csrf(client):
    response = client.get("/")
    match = re.search(
        r'name="csrf_token" value="([^"]+)"', response.get_data(as_text=True)
    )
    return match.group(1)
