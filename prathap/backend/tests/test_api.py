from fastapi.testclient import TestClient
from app.main import app
client=TestClient(app)
def payload(): return {'region':'singapore-cbd','observations':[{'id':'a','latitude':1.2840,'longitude':103.8520,'accuracy_m':30},{'id':'b','latitude':1.2842,'longitude':103.8521,'accuracy_m':30}]}
def test_health():
 response=client.get('/health').json()
 assert response['status']=='ok' and 'singapore-amk' in response['regions']
def test_hmm_preserves_ids_and_matches():
 r=client.post('/api/match',json=payload()); assert r.status_code==200; assert [x['id'] for x in r.json()['matches']]==['a','b']; assert all(x['status']=='MATCHED' for x in r.json()['matches'])
def test_out_of_bounds_is_unmatched():
 r=client.post('/api/match',json={'observations':[{'id':'x','latitude':40.7,'longitude':-74}]}); assert r.json()['matches'][0]['status']=='UNMATCHED'
def test_invalid_coordinate_rejected(): assert client.post('/api/match',json={'observations':[{'id':'x','latitude':91,'longitude':0}]}).status_code==422
def test_timestamped_observations_sort_but_keep_identity():
 r=client.post('/api/match',json={'region':'singapore-cbd','observations':[{'id':'later','latitude':1.2842,'longitude':103.8521,'timestamp':'2026-01-01T00:01:00Z','accuracy_m':10},{'id':'earlier','latitude':1.284,'longitude':103.852,'timestamp':'2026-01-01T00:00:00Z','accuracy_m':10}]})
 assert [x['id'] for x in r.json()['matches']]==['earlier','later']
def test_upload_cap_rejects_csv_and_gpx():
 huge=b'x'*(5*1024*1024+1)
 assert client.post('/api/import/csv',files={'file':('x.csv',huge,'text/csv')}).status_code==413
 assert client.post('/api/import/gpx',files={'file':('x.gpx',huge,'application/gpx+xml')}).status_code==413
def test_coverage_reports_selected_region_mismatch():
 observations=[{'id':'amk','latitude':1.37793,'longitude':103.87128,'accuracy_m':15}]
 inside=client.post('/api/coverage',json={'region':'singapore-amk','observations':observations})
 outside=client.post('/api/coverage',json={'region':'singapore-cbd','observations':observations})
 assert inside.status_code==200 and inside.json()['outside_network_count']==0
 assert outside.status_code==200 and outside.json()['outside_network_count']==1
 assert 'no pedestrian candidate' in outside.json()['warning']
def test_zigzag_demo_has_declared_truth_and_recovers_the_known_path():
 scenario=client.get('/api/scenarios/zigzag-noise').json()
 assert scenario['reference_points'] != scenario['observations']
 matched=client.post('/api/match',json={key:scenario[key] for key in ('region','observations','intended_route')}|{'algorithm':'hmm'})
 assert matched.status_code==200 and all(item['status']=='MATCHED' for item in matched.json()['matches'])
 evaluation=client.post('/api/evaluate',json={key:scenario[key] for key in ('region','observations','reference_points')}|{'algorithm':'hmm'})
 assert evaluation.status_code==200 and evaluation.json()['algorithms']['hmm']['mean_m'] < 10
def test_manhattan_parallel_jump_scenario_is_wired():
 catalog=client.get('/api/scenarios').json()
 assert any(item['id']=='manhattan-parallel-jump' for item in catalog)
 scenario=client.get('/api/scenarios/manhattan-parallel-jump').json()
 assert scenario['region']=='manhattan' and scenario['synthetic'] is True
 assert scenario['reference_points'] != scenario['observations']
 matched=client.post('/api/match',json={key:scenario[key] for key in ('region','observations','intended_route')})
 assert matched.status_code==200
 assert len(matched.json()['matches'])==len(scenario['observations'])
 assert matched.json().get('route_progress') is not None
