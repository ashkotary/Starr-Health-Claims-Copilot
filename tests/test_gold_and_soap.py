import json
from pathlib import Path
import xml.etree.ElementTree as ET

from backend.soap.adapter import CoreAdapter, CORE_NS, SOAP_NS

ROOT = Path(__file__).resolve().parents[1]


def test_gold_set_is_indexed_by_claim_id():
    gold = json.loads((ROOT / "data" / "gold_set_20.json").read_text())
    by_id = {row["claim_id"]: row for row in gold}
    assert len(by_id) == 20
    assert by_id["CLM001"]["decision"] == "approve"
    assert by_id["CLM001"]["payable_amount"] == 51300
    assert by_id["CLM020"]["claim_id"] == "CLM020"


def test_soap_envelope_uses_starr_namespace_and_operation():
    xml = CoreAdapter._soap_xml("GetPolicy", {"SessionToken": "token", "PolicyNumber": "POLICY-1"})
    root = ET.fromstring(xml)
    body = root.find(f"{{{SOAP_NS}}}Body")
    operation = list(body)[0]
    assert operation.tag == f"{{{CORE_NS}}}GetPolicy"
    assert operation.find(f"{{{CORE_NS}}}PolicyNumber").text == "POLICY-1"


def test_unknown_plan_does_not_default_to_smart():
    from backend.adjudication.engine import adjudicate
    result = adjudicate({"total_billed": 1000}, "POLICY-1", {})
    assert result["decision"] == "query"
    assert result["policy_used"] is None
