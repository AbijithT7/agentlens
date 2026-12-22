"""Starter evaluation: rule-based output scoring and statistical drift checks."""
from __future__ import annotations
import re
from typing import Iterable


def rule_based_score(actual: str, expected: str, mode: str="exact") -> dict:
    """Score one result. Modes: exact, contains, regex. This is a transparent baseline scorer."""
    actual_s=str(actual).strip(); expected_s=str(expected).strip()
    if mode=="exact": passed=actual_s.casefold()==expected_s.casefold()
    elif mode=="contains": passed=expected_s.casefold() in actual_s.casefold()
    elif mode=="regex": passed=re.search(expected_s,actual_s,re.I) is not None
    else: raise ValueError("mode must be exact, contains, or regex")
    return {"passed":passed,"score":1.0 if passed else 0.0,"mode":mode,
            "actual":actual_s,"expected":expected_s}


def ks_drift(values_a: Iterable[float], values_b: Iterable[float], alpha: float=0.05) -> dict:
    """Two-sample KS test for continuous metrics such as latency or cost."""
    from scipy.stats import ks_2samp
    a=list(values_a); b=list(values_b)
    if len(a)<2 or len(b)<2: raise ValueError("KS test needs at least two observations in each run")
    result=ks_2samp(a,b,alternative="two-sided",method="auto")
    return {"test":"two_sample_ks","statistic":float(result.statistic),
            "p_value":float(result.pvalue),"alpha":alpha,
            "drift_detected":bool(result.pvalue<alpha),"n_a":len(a),"n_b":len(b)}


def proportion_drift(success_a: int, total_a: int, success_b: int, total_b: int, alpha: float=0.05) -> dict:
    """Two-sided two-proportion z-test for success-rate changes."""
    from math import sqrt
    from scipy.stats import norm
    if min(total_a,total_b)<=0: raise ValueError("Both sample sizes must be positive")
    if not (0<=success_a<=total_a and 0<=success_b<=total_b): raise ValueError("success counts must be within totals")
    p1=success_a/total_a; p2=success_b/total_b
    pooled=(success_a+success_b)/(total_a+total_b)
    se=sqrt(pooled*(1-pooled)*(1/total_a+1/total_b))
    if se==0: z=0.0 if p1==p2 else float("inf"); p=1.0 if p1==p2 else 0.0
    else:
        z=(p1-p2)/se; p=float(2*norm.sf(abs(z)))
    return {"test":"two_proportion_z","rate_a":p1,"rate_b":p2,"z_statistic":z,
            "p_value":p,"alpha":alpha,"drift_detected":bool(p<alpha),
            "success_a":success_a,"total_a":total_a,"success_b":success_b,"total_b":total_b}


def evaluate_expected_output(actual: str, expected: str, mode: str="exact") -> dict:
    return rule_based_score(actual,expected,mode)
