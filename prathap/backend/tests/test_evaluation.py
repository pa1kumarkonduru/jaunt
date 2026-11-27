from app.evaluation import evaluate
from app.graph import demo_graph
from app.models import Observation
def test_evaluation_reports_all_denominators_and_unmatched():
    observations=[Observation(id='a',latitude=1.283,longitude=103.85,accuracy_m=5),Observation(id='b',latitude=2,longitude=2,accuracy_m=5)]
    result=evaluate(demo_graph(),observations,[(1.283,103.85),(2,2)])
    assert result['denominator_observations']==2
    assert result['algorithms']['hmm']['unmatched_count']==1
    assert result['algorithms']['nearest']['coverage_percent']==50
