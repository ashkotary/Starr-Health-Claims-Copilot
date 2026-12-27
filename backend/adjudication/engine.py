from datetime import date
import re

NON_PAYABLE=["admission kit","toiletries","attendant charges","documentation charges","gloves","diet charges for attendant","telephone charges","cosmetic charges"]

def policy_key(policy_number):
    # The index only supplies policy numbers, not plan names. Core adapter supplies plan in production.
    # Fallback uses prefix/number heuristic only as a configurable mapping, never as a final production assertion.
    return "unknown"

def adjudicate(extracted, policy_number, member=None, policy_text=None):
    member=member or {}
    age=member.get("age"); plan=(member.get("plan") or policy_key(policy_number)).lower()
    if "family" in plan: kind="family"
    elif "senior" in plan: kind="senior"
    elif "smart" in plan: kind="smart"
    else: kind="unknown"
    if kind not in ("smart","family","senior"):
        return {"decision":"query","payable_amount":0.0,
                "fields":{k:extracted.get(k) for k in ["patient_name","admission_date","discharge_date","diagnosis","total_billed"]},
                "reason":"Policy plan could not be verified from core member data; officer review required.",
                "line_items":[],"policy_clauses":[],"missing_fields":["member_plan","age","sum_insured","first_policy_start_date"],
                "policy_used":None,"calculation_note":"No policy was guessed. Connect the SOAP member lookup and map its verified plan to Smart Health, Family Floater or Senior Care."}
    si=float(member.get("sum_insured") or 500000)
    room_limit={"smart":si*.01,"family":6000,"senior":5000}[kind]
    icu_limit={"smart":si*.02,"family":12000,"senior":10000}[kind]
    cataract_limit={"smart":40000,"family":35000,"senior":30000}[kind]
    copay_rate={"smart":.10 if age is not None and int(age)>=61 else 0,"family":0,"senior":.20}[kind]
    billed=float(extracted.get("total_billed") or 0)
    items=extracted.get("line_items") or []
    deductions=[]; clauses=["5.1"]
    admissible=billed
    # Explicit itemized deductions; OCR extraction is deliberately conservative.
    for item in items:
        desc=str(item.get("description","")).lower()
        if any(x in desc for x in NON_PAYABLE):
            amount=float(item.get("amount") or 0); admissible-=amount
            deductions.append({"item":desc,"deduction":amount,"reason":"Non-payable item","clause":"5.1"})
    diagnosis=(extracted.get("diagnosis") or "").lower()
    if "cataract" in diagnosis:
        admissible=min(admissible,cataract_limit); clauses.append("4.3")
        deductions.append({"item":"Cataract sub-limit","deduction":max(0,billed-admissible),"reason":f"Limit INR {cataract_limit:,.0f} per eye","clause":"4.3"})
    # Room-rent proportionate deductions require room rent and eligible charge breakdown.
    room=extracted.get("room_rent_per_day")
    days=extracted.get("length_of_stay")
    if room and days and float(room)>room_limit:
        ratio=room_limit/float(room)
        eligible=float(extracted.get("proportionate_charge_total") or 0)
        reduction=eligible*(1-ratio); admissible-=reduction; clauses.extend(["4.1","4.2"])
        deductions.append({"item":"Proportionate deduction","deduction":reduction,"reason":f"Room rent above INR {room_limit:,.0f}/day; ratio {ratio:.4f}","clause":"4.2"})
    # Waiting-period checks need trusted core policy inception date.
    start=member.get("first_policy_start_date")
    admission=extracted.get("admission_date")
    if start and admission:
        try:
            days_active=(date.fromisoformat(admission)-date.fromisoformat(start)).days
            if days_active<30 and "accident" not in diagnosis:
                admissible=0; clauses.append("3.1")
                deductions.append({"item":"Initial waiting period","deduction":billed,"reason":"Illness within first 30 days","clause":"3.1"})
            if "cataract" in diagnosis and days_active<730:
                admissible=0; clauses.append("3.2")
                deductions.append({"item":"Specific waiting period","deduction":billed,"reason":"Cataract before 24 months continuous cover","clause":"3.2"})
        except ValueError: pass
    before_copay=max(0,admissible)
    if copay_rate:
        admissible*=1-copay_rate; clauses.append("6.1")
        deductions.append({"item":"Co-payment","deduction":before_copay*copay_rate,"reason":f"{copay_rate:.0%} co-payment","clause":"6.1"})
    payable=round(max(0,min(billed,admissible)),2)
    decision="approve" if billed>0 and payable>=billed-0.01 else ("partial" if payable>0 else "reject")
    missing=[k for k in ["patient_name","admission_date","discharge_date","diagnosis","total_billed"] if not extracted.get(k)]
    if missing: decision="query"
    return {"decision":decision,"payable_amount":payable,"fields":{k:extracted.get(k) for k in
            ["patient_name","admission_date","discharge_date","diagnosis","total_billed"]},
            "reason":"; ".join(d["reason"] for d in deductions) or "Payable subject to verified policy and core-system data",
            "line_items":[{"description":d["item"],"payable_amount":None,"deduction":d["deduction"],"reason":d["reason"],"policy_clause":d["clause"]} for d in deductions],
            "policy_clauses":sorted(set(clauses)),"missing_fields":missing,
            "policy_used":kind,"calculation_note":"Production adjudication requires trusted member age, plan, sum insured, inception date and itemized bill data from the SOAP core."}
