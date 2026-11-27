"""Evaluate JSON input with independently defined reference points.
Input: {region, observations:[...], reference_points:[{latitude,longitude},...]}
Writes JSON plus a flat CSV summary. No reference is inferred from matcher output.
"""
import argparse,csv,json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.graph import load_region, demo_graph
from app.models import Observation
from app.evaluation import evaluate
p=argparse.ArgumentParser(); p.add_argument('input'); p.add_argument('--out',default='data/evaluation-results.json'); a=p.parse_args()
try: data=json.loads(Path(a.input).read_text())
except json.JSONDecodeError as exc: p.error(f'Input must be valid JSON: {exc.msg}')
observations=[Observation(**x) for x in data['observations']]; refs=[(x['latitude'],x['longitude']) for x in data['reference_points']]
graph=demo_graph() if data['region']=='demo-grid' else load_region(data['region'])
result=evaluate(graph,observations,refs); result.update({'region':data['region'],'reference_source':data.get('reference_source','UNSPECIFIED')})
out=Path(a.out); out.parent.mkdir(exist_ok=True); out.write_text(json.dumps(result,indent=2)+'\n')
with out.with_suffix('.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['algorithm','count','mean_m','median_m','p95_m','rmse_m','matched_count','unmatched_count','coverage_percent','processing_ms']);w.writeheader()
 for name,row in result['algorithms'].items():w.writerow({'algorithm':name,**{k:row.get(k) for k in w.fieldnames if k!='algorithm'}})
print(json.dumps(result,indent=2))
