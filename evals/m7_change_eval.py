"""Synthetic M7 smoke evaluation; these cases are not the supplied gold set."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.adjudication.engine import adjudicate


CASES = [
    {"name": "daycare_room_rent_waiver", "claim": {
        "patient_name": "Synthetic A", "admission_date": "2027-01-02", "discharge_date": "2027-01-02",
        "diagnosis": "Cataract follow-up", "total_billed": 60000, "room_rent_per_day": 12000,
        "length_of_stay": 1, "proportionate_charge_total": 10000, "line_items": []},
     "member": {"plan": "Family Floater", "age": 40, "sum_insured": 500000, "first_policy_start_date": "2020-01-01"},
     "network": True, "before": 30000.00},
    {"name": "family_non_network", "claim": {
        "patient_name": "Synthetic B", "admission_date": "2027-01-03", "discharge_date": "2027-01-04",
        "diagnosis": "Fever", "total_billed": 100000, "line_items": []},
     "member": {"plan": "Family Floater", "age": 40, "sum_insured": 500000, "first_policy_start_date": "2020-01-01"},
     "network": False, "before": 100000.00},
    {"name": "senior_daycare_non_network", "claim": {
        "patient_name": "Synthetic C", "admission_date": "2027-01-05", "discharge_date": "2027-01-05",
        "diagnosis": "Dialysis", "total_billed": 50000, "room_rent_per_day": 15000,
        "length_of_stay": 1, "proportionate_charge_total": 10000, "line_items": [],
        "documents": [{"text": "Discharge summary: day care"}]},
     "member": {"plan": "Senior Care", "age": 70, "sum_insured": 500000, "first_policy_start_date": "2020-01-01"},
     "network": False, "before": 34666.67},
    {"name": "pre_cutoff_legacy_non_network", "claim": {
        "patient_name": "Synthetic D", "admission_date": "2026-12-31", "discharge_date": "2027-01-02",
        "diagnosis": "General treatment", "total_billed": 50000, "line_items": []},
     "member": {"plan": "Senior Care", "age": 70, "sum_insured": 500000, "first_policy_start_date": "2020-01-01"},
     "network": False, "before": 40000.00},
    {"name": "smart_age_65_non_network", "claim": {
        "patient_name": "Synthetic E", "admission_date": "2027-01-06", "discharge_date": "2027-01-07",
        "diagnosis": "Fever", "total_billed": 80000, "line_items": []},
     "member": {"plan": "Smart Health", "age": 65, "sum_insured": 500000, "first_policy_start_date": "2020-01-01"},
     "network": False, "before": 72000.00},
]


def main():
    print("case,before_payable,after_payable,claim_type,rules_version,decision")
    for item in CASES:
        result = adjudicate(item["claim"], "SYNTHETIC", item["member"], network=item["network"])
        print(f'{item["name"]},{item["before"]:.2f},{result["payable_amount"]:.2f},'
              f'{result["claim_type"]},{result["rules_version"]},{result["decision"]}')


if __name__ == "__main__":
    main()
