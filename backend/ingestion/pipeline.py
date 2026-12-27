import asyncio, re, hashlib
from pathlib import Path

def classify(text, filename):
    t=(text+" "+filename).lower()
    if any(x in t for x in ["discharge","diagnosis","discharged"]): return "discharge"
    if any(x in t for x in ["prescription","rx","tablet","dosage"]): return "prescription"
    if any(x in t for x in ["member id","policy number","date of birth","insured"]): return "id"
    if any(x in t for x in ["bill","invoice","amount","total","room rent"]): return "bill"
    if any(x in t for x in ["lab","pathology","investigation","report"]): return "lab"
    return "other"

def extract_text(path):
    p=Path(path); text=""
    try:
        if p.suffix.lower()==".pdf":
            import fitz
            doc=fitz.open(p); text="\n".join(page.get_text() for page in doc)
            if not text.strip():
                # OCR rendered PDF pages where available.
                try:
                    import pytesseract
                    from PIL import Image
                    for page in doc:
                        pix=page.get_pixmap(dpi=180)
                        import io
                        text += "\n"+pytesseract.image_to_string(Image.open(io.BytesIO(pix.tobytes("png"))))
                except Exception: pass
        else:
            import pytesseract
            from PIL import Image
            text=pytesseract.image_to_string(Image.open(p))
    except Exception:
        text=""
    return text

def parse_fields(text):
    def match(pattern):
        m=re.search(pattern,text,re.I|re.M); return m.group(1).strip() if m else None
    patient=match(r"(?:patient|name of patient|insured name)\s*[:\-]\s*([A-Za-z .]+)")
    dates=re.findall(r"\b(20\d{2}[-/]\d{2}[-/]\d{2})\b",text)
    amounts=[float(x.replace(",","")) for x in re.findall(r"(?:₹|INR|Rs\.?)?\s*([\d,]+\.\d{2}|[\d,]{3,})",text)]
    total=match(r"(?:grand total|net amount|total bill|total)\s*[:\-]?\s*(?:₹|INR|Rs\.?)?\s*([\d,]+(?:\.\d{1,2})?)")
    diagnosis=match(r"(?:diagnosis|provisional diagnosis)\s*[:\-]\s*([^\n]+)")
    return {"patient_name":patient,"admission_date":dates[0] if dates else None,
            "discharge_date":dates[-1] if len(dates)>1 else None,"diagnosis":diagnosis,
            "total_billed":float(total.replace(",","")) if total else (max(amounts) if amounts else None),
            "line_items":[]}

async def process_files(paths):
    docs=[]; combined=[]; seen=set()
    for path in paths:
        p=Path(path); raw=p.read_bytes()
        digest=hashlib.sha256(raw).hexdigest()
        duplicate=digest in seen; seen.add(digest)
        text=await asyncio.to_thread(extract_text,path)
        doc={"filename":p.name,"sha256":digest,"duplicate":duplicate,"classification":classify(text,p.name),
             "text":text[:12000],"page":1,"source":str(p)}
        docs.append(doc); combined.append(text)
    full="\n".join(combined)
    fields=parse_fields(full)
    fields["documents"]=docs
    fields["source_pages"]=[{"field":k,"filename":next((d["filename"] for d in docs if d["text"]),None),"page":1}
                            for k in ["patient_name","admission_date","discharge_date","diagnosis","total_billed"]]
    return fields
