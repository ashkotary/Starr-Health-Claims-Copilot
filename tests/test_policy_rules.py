from backend.adjudication.engine import adjudicate

def test_senior_copay():
    x={"total_billed":100000,"diagnosis":"Pneumonia","line_items":[]}
    r=adjudicate(x,"x",{"plan":"senior","age":65,"sum_insured":500000})
    assert r["payable_amount"]==80000
    assert "6.1" in r["policy_clauses"]

def test_family_no_copay():
    x={"total_billed":100000,"diagnosis":"Pneumonia","line_items":[]}
    r=adjudicate(x,"x",{"plan":"family","age":65,"sum_insured":500000})
    assert r["payable_amount"]==100000
    assert "6.1" not in r["policy_clauses"]

def test_cataract_family_limit():
    x={"total_billed":50000,"diagnosis":"Cataract","line_items":[]}
    r=adjudicate(x,"x",{"plan":"family","age":40,"sum_insured":500000})
    assert r["payable_amount"]==35000
