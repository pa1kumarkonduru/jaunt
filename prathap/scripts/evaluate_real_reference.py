"""Evaluate a GPX recording against a separately documented route annotation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.evaluation import evaluate_reference_route
from app.graph import load_region
from app.models import Observation

p = argparse.ArgumentParser()
p.add_argument('gpx')
p.add_argument('reference')
p.add_argument('--out', default='data/real/2026-11-25-amk-reference-evaluation.json')
a = p.parse_args()

raw = Path(a.gpx).read_bytes()
root = ET.fromstring(raw)
observations = [
    Observation(id=str(i), latitude=node.get('lat'), longitude=node.get('lon'), timestamp=node.findtext('{*}time'))
    for i, node in enumerate(root.findall('.//{*}trkpt'), 1)
]
reference = json.loads(Path(a.reference).read_text())
route = [(point['latitude'], point['longitude']) for point in reference['route_points']]
events = reference.get('events', [])
result = evaluate_reference_route(load_region(reference['region']), observations, route, events=events)
# Drop non-JSON frozenset leftovers if any slipped through
if 'reference_path_labels' in result:
    result['reference_path_labels'].pop('physical_keys', None)
result.update({
    'recording': Path(a.gpx).name,
    'recording_sha256': hashlib.sha256(raw).hexdigest(),
    'region': reference['region'],
    'reference_source': reference['source'],
    'reference_description': reference['route_description'],
    'reference_limitations': reference['limitations'],
    'event_notes': reference.get('event_notes'),
    'grading': {
        'hmm_improves_route_distance_vs_nearest': (
            result['algorithms']['hmm']['mean_m'] is not None
            and result['algorithms']['nearest']['mean_m'] is not None
            and result['algorithms']['hmm']['mean_m'] < result['algorithms']['nearest']['mean_m']
        ),
        'hmm_improves_correct_edge_vs_nearest': (
            result['algorithms']['hmm']['correctly_matched_percent']
            > result['algorithms']['nearest']['correctly_matched_percent']
        ),
        'default_algorithm_recommendation': 'nearest',
        'framing': (
            'Honest graded package: report route-distance and path-proxy edge metrics; '
            'do not claim HMM primacy when metrics show otherwise.'
        ),
    },
})
out = Path(a.out)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
