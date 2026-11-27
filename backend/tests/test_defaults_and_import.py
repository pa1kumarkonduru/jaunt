"""Defaults, import limits, and reference path-proxy edge labelling."""
from fastapi.testclient import TestClient
from app.main import app
from app.models import MatchRequest, Observation
from app.evaluation import densify_polyline, evaluate_reference_route, map_match_reference_edges
from app.graph import demo_graph

client = TestClient(app)

def test_default_algorithm_is_nearest():
    assert MatchRequest.model_fields['algorithm'].default == 'nearest'
    health = client.get('/health').json()
    assert health['default_algorithm'] == 'nearest'
    response = client.post('/api/match', json={
        'region': 'singapore-cbd',
        'observations': [
            {'id': 'a', 'latitude': 1.2840, 'longitude': 103.8520, 'accuracy_m': 15},
            {'id': 'b', 'latitude': 1.2842, 'longitude': 103.8521, 'accuracy_m': 15},
        ],
    })
    assert response.status_code == 200
    assert response.json()['algorithm'] == 'nearest'

def test_csv_import_sorts_timestamped_rows_and_keeps_ids():
    csv_body = (
        'id,latitude,longitude,timestamp\n'
        'later,1.2842,103.8521,2026-01-01T00:01:00Z\n'
        'earlier,1.2840,103.8520,2026-01-01T00:00:00Z\n'
    ).encode()
    imported = client.post('/api/import/csv', files={'file': ('trace.csv', csv_body, 'text/csv')})
    assert imported.status_code == 200
    observations = imported.json()['observations']
    assert [item['id'] for item in observations] == ['later', 'earlier']
    matched = client.post('/api/match', json={
        'region': 'singapore-cbd',
        'observations': observations,
    })
    assert [item['id'] for item in matched.json()['matches']] == ['earlier', 'later']

def test_gpx_import_rejects_non_gpx_extension():
    assert client.post(
        '/api/import/gpx',
        files={'file': ('trace.txt', b'<gpx></gpx>', 'application/gpx+xml')},
    ).status_code == 415

def test_reference_path_proxy_labels_produce_correctness_metric():
    graph = demo_graph()
    route = [(1.2830, 103.8500), (1.2830, 103.8521), (1.2851, 103.8521)]
    labels = map_match_reference_edges(graph, route, step_m=20)
    assert labels['unique_physical_edges'] >= 1
    densified = densify_polyline(route, step_m=20)
    assert len(densified) >= len(route)
    observations = [
        Observation(id='1', latitude=1.28302, longitude=103.85005, accuracy_m=8),
        Observation(id='2', latitude=1.28302, longitude=103.8510, accuracy_m=8),
        Observation(id='3', latitude=1.2840, longitude=103.85212, accuracy_m=8),
    ]
    report = evaluate_reference_route(graph, observations, route, events=[{'type': 'turn', 'label': 'demo'}])
    for algorithm in ('nearest', 'hmm', 'hmm_uncertain'):
        assert report['algorithms'][algorithm]['correctly_matched_percent'] is not None
        assert 0 <= report['algorithms'][algorithm]['correctly_matched_percent'] <= 100
    assert report['events'][0]['type'] == 'turn'
    assert 'path-proxy' in report['algorithms']['nearest']['correctness_note']
