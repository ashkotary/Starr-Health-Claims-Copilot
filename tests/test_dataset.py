import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_all_60_claim_folders_present():
    index=json.loads((ROOT/"data/claims_index.json").read_text())
    assert len(index)==60
    assert {x["claim_id"] for x in index}=={f"CLM{i:03d}" for i in range(1,61)}
    assert all((ROOT/"data/claims"/x["claim_id"]).is_dir() for x in index)
def test_gold_set_has_20_claims():
    gold=json.loads((ROOT/"data/gold_set_20.json").read_text())
    assert len(gold)==20
