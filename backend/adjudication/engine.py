from datetime import date, datetime
import re

NEW_RULES_FROM = date(2027, 1, 1)
NON_PAYABLE = ["admission kit", "toiletries", "attendant charges", "documentation charges",
               "gloves", "diet charges for attendant", "telephone charges", "cosmetic charges"]


def policy_key(policy_number):
    # The index only supplies policy numbers, not plan names. Core adapter supplies plan in production.
    return "unknown"


def _parse_date(value):
    if not value:
        return None
    value = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(value[:10], fmt).date()
        except ValueError:
            pass
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _claim_type(extracted):
    docs = extracted.get("documents") or []
    text = "\n".join(str(d.get("text", "")) for d in docs)
    # Include explicitly supplied discharge-summary text when available.
    text += "\n" + str(extracted.get("discharge_summary") or "")
    if re.search(r"\bday[ -]?care\b", text, re.I):
        return "daycare"
    admission = _parse_date(extracted.get("admission_date"))
    discharge = _parse_date(extracted.get("discharge_date"))
    if admission and discharge and admission == discharge:
        return "daycare"
    return "inpatient"


def adjudicate(extracted, policy_number, member=None, policy_text=None, network=None):
    member = member or {}
    admission = _parse_date(extracted.get("admission_date"))
    claim_type = _claim_type(extracted)
    if admission is None:
        rules_version = "date_unresolved"
        new_rules = False
    else:
        new_rules = admission >= NEW_RULES_FROM
        rules_version = "2027-01-01" if new_rules else "legacy"

    age = member.get("age")
    plan = (member.get("plan") or policy_key(policy_number)).lower()
    if "family" in plan:
        kind = "family"
    elif "senior" in plan:
        kind = "senior"
    elif "smart" in plan:
        kind = "smart"
    else:
        kind = "unknown"

    fields = {k: extracted.get(k) for k in
              ["patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed"]}
    if kind not in ("smart", "family", "senior"):
        return {"decision": "query", "payable_amount": 0.0, "claim_type": claim_type,
                "rules_version": rules_version, "network": network, "fields": fields,
                "reason": f"Claim type: {claim_type}. Policy plan could not be verified from core member data; officer review required.",
                "line_items": [], "policy_clauses": [], "missing_fields": [
                    "member_plan", "age", "sum_insured", "first_policy_start_date"],
                "policy_used": None,
                "calculation_note": "No policy was guessed. Connect the SOAP member lookup and map its verified plan to Smart Health, Family Floater or Senior Care."}

    si = float(member.get("sum_insured") or 500000)
    room_limit = {"smart": si * .01, "family": 6000, "senior": 5000}[kind]
    cataract_limit = {"smart": 40000, "family": 35000, "senior": 30000}[kind]
    age_copay = {"smart": .10 if age is not None and int(age) >= 61 else 0,
                 "family": 0, "senior": .20}[kind]
    billed = float(extracted.get("total_billed") or 0)
    items = extracted.get("line_items") or []
    deductions = []
    clauses = ["5.1"]
    admissible = billed

    for item in items:
        desc = str(item.get("description", "")).lower()
        if any(x in desc for x in NON_PAYABLE):
            amount = float(item.get("amount") or 0)
            admissible -= amount
            deductions.append({"item": desc, "deduction": amount,
                               "reason": "Non-payable item", "clause": "5.1"})

    diagnosis = (extracted.get("diagnosis") or "").lower()
    if "cataract" in diagnosis:
        prior = admissible
        admissible = min(admissible, cataract_limit)
        clauses.append("4.3")
        deductions.append({"item": "Cataract sub-limit", "deduction": max(0, prior - admissible),
                           "reason": f"Limit INR {cataract_limit:,.0f} per eye", "clause": "4.3"})

    # The 2027 day-care waiver affects only room-rent capping/proportionate deductions.
    room = extracted.get("room_rent_per_day")
    days = extracted.get("length_of_stay")
    if not (new_rules and claim_type == "daycare") and room and days and float(room) > room_limit:
        ratio = room_limit / float(room)
        eligible = float(extracted.get("proportionate_charge_total") or 0)
        reduction = eligible * (1 - ratio)
        admissible -= reduction
        clauses.extend(["4.1", "4.2"])
        deductions.append({"item": "Proportionate deduction", "deduction": reduction,
                           "reason": f"Room rent above INR {room_limit:,.0f}/day; ratio {ratio:.4f}",
                           "clause": "4.2"})

    start = _parse_date(member.get("first_policy_start_date"))
    if start and admission:
        days_active = (admission - start).days
        if days_active < 30 and "accident" not in diagnosis:
            prior = max(0, admissible)
            admissible = 0
            clauses.append("3.1")
            deductions.append({"item": "Initial waiting period", "deduction": prior,
                               "reason": "Illness within first 30 days", "clause": "3.1"})
        if "cataract" in diagnosis and days_active < 730:
            prior = max(0, admissible)
            admissible = 0
            clauses.append("3.2")
            deductions.append({"item": "Specific waiting period", "deduction": prior,
                               "reason": "Cataract before 24 months continuous cover", "clause": "3.2"})

    before_copay = max(0, admissible)
    total_copay = age_copay
    missing_network = False
    if new_rules:
        if network is False:
            total_copay = min(.30, age_copay + .15)
        elif network is None:
            # Do not guess network status or calculate a potentially wrong payable.
            missing_network = True
        else:
            missing_network = False
    else:
        missing_network = False

    if new_rules and network is None:
        missing_network = True
    if total_copay:
        admissible *= 1 - total_copay
        clauses.append("6.1")
        deductions.append({"item": "Co-payment", "deduction": before_copay * total_copay,
                           "reason": f"{total_copay:.0%} total co-payment", "clause": "6.1"})

    payable = round(max(0, min(billed, admissible)), 2)
    if missing_network:
        payable = 0.0  # query-only: no provisional amount based on an unknown hospital tier
    decision = "approve" if billed > 0 and payable >= billed - .01 else ("partial" if payable > 0 else "reject")
    missing = [k for k in ["patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed"]
               if not extracted.get(k)]
    if admission is None:
        missing.append("admission_date_for_rules_version")
        decision = "query"
    if missing_network:
        missing.append("hospital_network_status")
        decision = "query"
    if missing:
        decision = "query"

    reasons = [f"Claim type: {claim_type}"]
    reasons.extend(d["reason"] for d in deductions)
    if new_rules and claim_type == "daycare":
        reasons.append("2027 day-care rule: room-rent cap and proportionate deduction not applied")
    if new_rules and network is False:
        reasons.append("Non-network hospital co-pay included")
    if missing_network:
        reasons.append("Hospital network status is unknown; officer confirmation required")
    return {"decision": decision, "payable_amount": payable, "claim_type": claim_type,
            "rules_version": rules_version, "network": network, "fields": fields,
            "reason": "; ".join(reasons) or "Payable subject to verified policy and core-system data",
            "line_items": [{"description": d["item"], "payable_amount": None, "deduction": d["deduction"],
                            "reason": d["reason"], "policy_clause": d["clause"]} for d in deductions],
            "policy_clauses": sorted(set(clauses)), "missing_fields": missing,
            "policy_used": kind,
            "calculation_note": "Production adjudication requires trusted member age, plan, sum insured, inception date and itemized bill data from the SOAP core."}
