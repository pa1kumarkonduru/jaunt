#!/usr/bin/env python3
"""Scripted API smoke: health, regions, scenario match with default algorithm."""
from __future__ import annotations
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8000'

def get(path: str):
    with urllib.request.urlopen(f'{BASE}{path}', timeout=30) as response:
        return json.loads(response.read().decode())

def post(path: str, payload: dict):
    request = urllib.request.Request(
        f'{BASE}{path}',
        data=json.dumps(payload).encode(),
        headers={'content-type': 'application/json'},
        method='POST',
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode())

def main():
    health = get('/health')
    assert health['status'] == 'ok', health
    assert 'singapore-amk' in health['regions'], health
    assert health.get('default_algorithm') == 'nearest', health
    regions = get('/api/regions')
    assert {item['id'] for item in regions} >= {'manhattan', 'singapore-cbd', 'singapore-amk'}
    scenarios = get('/api/scenarios')
    assert scenarios, 'expected bundled scenarios'
    scenario = get(f"/api/scenarios/{scenarios[0]['id']}")
    match = post('/api/match', {
        'region': scenario['region'],
        'observations': scenario['observations'],
        'intended_route': scenario.get('intended_route'),
    })
    assert match['algorithm'] == 'nearest'
    assert match['matches'], match
    print(json.dumps({
        'ok': True,
        'health': health,
        'region_count': len(regions),
        'scenario_id': scenarios[0]['id'],
        'match_algorithm': match['algorithm'],
        'matched': sum(1 for item in match['matches'] if item['status'] == 'MATCHED'),
        'unmatched': sum(1 for item in match['matches'] if item['status'] == 'UNMATCHED'),
        'processing_ms': match['processing_ms'],
    }, indent=2))

if __name__ == '__main__':
    try:
        main()
    except urllib.error.URLError as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}), file=sys.stderr)
        sys.exit(1)
