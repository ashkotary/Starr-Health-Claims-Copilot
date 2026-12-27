from datetime import date
def fraud_signals(claim_id, extracted, claims):
    flags=[]
    docs=extracted.get("documents",[])
    if any(d.get("duplicate") for d in docs): flags.append("duplicate_bill")
    a=extracted.get("admission_date"); d=extracted.get("discharge_date")
    if a and d:
        try:
            if date.fromisoformat(d)<date.fromisoformat(a): flags.append("impossible_dates")
        except ValueError: flags.append("impossible_dates")
    billed=extracted.get("total_billed")
    lines=extracted.get("line_items") or []
    if billed is not None and lines:
        total=sum(float(x.get("amount") or 0) for x in lines)
        if abs(total-float(billed))>max(1,float(billed)*.01): flags.append("total_mismatch")
    names=[(c.get("extracted") or {}).get("patient_name") for c in claims.values() if c.get("claim_id")!=claim_id]
    name=extracted.get("patient_name")
    if name and name in names: flags.append("duplicate_bill")
    return sorted(set(flags))
