from backend.adjudication.engine import adjudicate


def member(plan="Family Floater", age=40, start="2020-01-01"):
    return {"plan": plan, "age": age, "sum_insured": 500000,
            "first_policy_start_date": start}


def claim(admission="2027-01-01", discharge="2027-01-02", **extra):
    row = {"patient_name": "Test Patient", "admission_date": admission,
           "discharge_date": discharge, "diagnosis": "General treatment",
           "total_billed": 60000, "room_rent_per_day": 12000,
           "length_of_stay": 2, "proportionate_charge_total": 10000,
           "line_items": []}
    row.update(extra)
    return row


def test_cutoff_before_and_on_2027_01_01():
    before = adjudicate(claim("2026-12-31", "2027-01-01"), "P", member(), network=False)
    on = adjudicate(claim(), "P", member(), network=False)
    assert before["rules_version"] == "legacy"
    assert on["rules_version"] == "2027-01-01"
    assert before["payable_amount"] == 55000
    assert on["payable_amount"] == 46750


def test_daycare_discharge_wording_skips_room_rent_from_2027():
    x = claim(discharge="2027-01-02", documents=[{"text": "Discharge summary: day-care procedure"}])
    result = adjudicate(x, "P", member(), network=True)
    assert result["claim_type"] == "daycare"
    assert result["payable_amount"] == 60000
    assert "Claim type: daycare" in result["reason"]


def test_same_day_is_daycare():
    result = adjudicate(claim("2027-01-02", "2027-01-02"), "P", member(), network=True)
    assert result["claim_type"] == "daycare"
    assert result["payable_amount"] == 60000


def test_pre_cutoff_daycare_keeps_legacy_room_rent_deduction():
    x = claim("2026-12-31", "2026-12-31", documents=[{"text": "day care"}])
    result = adjudicate(x, "P", member(), network=True)
    assert result["claim_type"] == "daycare"
    assert result["payable_amount"] == 55000
    assert result["rules_version"] == "legacy"


def test_post_cutoff_inpatient_still_gets_room_rent_deduction():
    result = adjudicate(claim(), "P", member(), network=True)
    assert result["claim_type"] == "inpatient"
    assert result["payable_amount"] == 55000


def test_family_non_network_15_percent():
    result = adjudicate(claim(room_rent_per_day=None, length_of_stay=None), "P",
                        member(), network=False)
    assert result["payable_amount"] == 51000


def test_smart_age_65_plus_non_network_is_25_percent():
    result = adjudicate(claim(room_rent_per_day=None, length_of_stay=None), "P",
                        member("Smart Health", 65), network=False)
    assert result["payable_amount"] == 45000


def test_senior_non_network_is_capped_at_30_percent():
    result = adjudicate(claim("2027-01-02", "2027-01-02",
                              room_rent_per_day=None, length_of_stay=None),
                        "P", member("Senior Care", 70), network=False)
    assert result["payable_amount"] == 42000  # 30% of 60,000


def test_pre_cutoff_non_network_does_not_add_new_15_percent():
    result = adjudicate(claim("2026-12-31", "2027-01-01",
                              room_rent_per_day=None, length_of_stay=None),
                        "P", member("Senior Care", 70), network=False)
    assert result["payable_amount"] == 48000


def test_nonpayables_and_waiting_period_still_apply_to_daycare():
    x = claim("2027-01-02", "2027-01-02",
              line_items=[{"description": "admission kit", "amount": 1000}])
    result = adjudicate(x, "P", member(start="2027-01-01"), network=True)
    assert result["payable_amount"] == 0
    assert "5.1" in result["policy_clauses"]
    assert "3.1" in result["policy_clauses"]


def test_cataract_sub_limit_and_waiting_period_still_apply_to_daycare():
    x = claim("2027-01-02", "2027-01-02", diagnosis="Cataract",
              total_billed=60000)
    result = adjudicate(x, "P", member("Family Floater", 40, "2026-01-01"),
                        network=True)
    assert result["payable_amount"] == 0
    assert "4.3" in result["policy_clauses"]
    assert "3.2" in result["policy_clauses"]


def test_unknown_network_status_queries_new_year_claim():
    result = adjudicate(claim(), "P", member(), network=None)
    assert result["decision"] == "query"
    assert result["payable_amount"] == 0
    assert "hospital_network_status" in result["missing_fields"]
    assert "unknown" in result["reason"].lower()


def test_missing_admission_date_does_not_guess_rules_version():
    x = claim(admission=None)
    result = adjudicate(x, "P", member(), network=True)
    assert result["rules_version"] == "date_unresolved"
    assert result["decision"] == "query"


def test_senior_example_50000_is_capped_at_30_percent():
    x = claim("2027-01-02", "2027-01-02", total_billed=50000,
              room_rent_per_day=None, length_of_stay=None)
    result = adjudicate(x, "P", member("Senior Care", 70), network=False)
    assert result["payable_amount"] == 35000
