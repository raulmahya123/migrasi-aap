import re
from dateutil import parser

def parse_date_safe(val):
    if val is None or str(val).strip() == "":
        return None
    try:
        return parser.parse(str(val), dayfirst=False, fuzzy=True).date()
    except Exception:
        return None

def to_amount(val):
    if val is None or str(val).strip() == "":
        return None
    s = str(val).replace("Rp", "").replace(".", "").replace(",", "").strip()
    return float(s) if re.search(r"\d", s) else None

def clean_phone(val):
    if val is None:
        return None
    s = str(val).strip()
    s = re.sub(r"\s+", "", s)
    return s or None

def clean_nik(val):
    if val is None:
        return None
    digits = re.sub(r"\D", "", str(val).strip())
    if digits == "" or digits == "125":
        return None
    return digits
