from src.storage.agentlens_data.evaluation import rule_based_score, ks_drift, proportion_drift

def test_rule_score():
    assert rule_based_score("4", "4")["passed"]
    assert not rule_based_score("5", "4")["passed"]
    assert rule_based_score("The answer is 4", "4", "contains")["passed"]

def test_ks():
    result=ks_drift([1,2,3,4],[10,11,12,13])
    assert result["drift_detected"]

def test_proportion():
    result=proportion_drift(95,100,60,100)
    assert result["drift_detected"]
