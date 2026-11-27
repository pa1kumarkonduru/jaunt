from datetime import datetime, timedelta, timezone
from app.graph import demo_graph, Edge, same_physical_geometry
from app.matcher import match, reconstruct, confidence
from app.models import Observation
from app.progress import estimate

def obs(i,lat,lon,seconds=0,accuracy=8):
    return Observation(id=str(i),latitude=lat,longitude=lon,accuracy_m=accuracy,timestamp=datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(seconds=seconds))
def test_same_edge_reverse_and_reconstruction():
    graph=demo_graph(); items=[obs(1,1.2831,103.85),obs(2,1.2842,103.85,30),obs(3,1.2833,103.85,60)]
    choices,_=match(graph,items,'hmm'); output=reconstruct(graph,choices)
    assert all(choices) and len(output)==2 and output[1][0] != output[1][-1]
def test_missing_and_off_network_are_unmatched():
    choices,_=match(demo_graph(),[obs(1,1.283,103.85),obs(2,2,2,200)],'hmm')
    assert choices[0] is not None and choices[1] is None
def test_progress_allows_real_backtrack_and_suppresses_jitter():
    route=[(1.0,1.0),(1.0,1.001)]
    result=estimate(route,[(1.0,1.0002),(1.0,1.00021),(1.0,1.00005)],[False]*3)
    assert result['observations'][1]['signed_change_m']==0 and any(e['type']=='BACKTRACK' for e in result['events'])
def test_ambiguous_candidates_are_not_high_confidence():
    graph=demo_graph(); choices,layers=match(graph,[obs(1,1.28335,103.85035,accuracy=40)],'hmm')
    level,score,_=confidence(choices[0],layers[0],False)
    assert level!='HIGH' and score<.75
def test_uncertainty_viterbi_abstains_on_isolated_jump_and_recovers():
    graph=demo_graph(); items=[obs(1,1.283,103.850,0),obs(2,1.284,103.852,2,accuracy=35),obs(3,1.2844,103.850,40)]
    choices,_=match(graph,items,'hmm_uncertain')
    assert choices[0] is not None and choices[1] is None and choices[2] is not None
def test_physical_geometry_equivalence_is_not_endpoint_equivalence():
    forward=Edge('a','u','v',((1.,1.),(1.,2.),(1.,3.)))
    reverse=Edge('b','v','u',tuple(reversed(forward.geometry)))
    parallel=Edge('c','u','v',((1.,1.),(1.1,2.),(1.,3.)))
    assert same_physical_geometry(forward,reverse)
    assert not same_physical_geometry(forward,parallel)
