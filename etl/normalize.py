"""
Normalization helpers for the ConsultBae merge pipeline.
Each function handles ONE specific messiness found in the raw data
(see README's Data Issues Report for the full list with examples).
"""
import re
from datetime import datetime


def normalize_phone(raw):
    """Strip all non-digits, then take the last 10 digits.
    Handles: '+919000000254', '9000000237', '09000000287',
             '919000000231', '+91-9000000131'
    Returns None if not a plausible phone (fewer than 10 digits)."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 10:
        return None
    return digits[-10:]


def normalize_email(raw):
    """Lowercase + trim. Returns None if empty or clearly not an email."""
    if not raw:
        return None
    e = raw.strip().lower()
    if "@" not in e:
        return None
    return e


def normalize_city(raw):
    """Trim whitespace, collapse internal spaces, title-case.
    Deliberately does NOT force-merge 'Gurgaon'/'Gurugram' or
    'Delhi'/'New Delhi'/'Delhi NCR' into one canonical label --
    that's a judgment call about *meaning*, not a formatting bug,
    and silently merging it would hide real information. Only
    whitespace/case is fixed here; the ambiguity is logged instead."""
    if not raw:
        return None
    c = re.sub(r"\s+", " ", raw.strip())
    return c.title()


def normalize_ctc(raw):
    """source1 'Current CTC' mixes two units: most rows are plain
    annual rupees (417964), but some are annual LAKHS written as a
    bare decimal (4.2 meaning Rs 4.2 Lakh = Rs 420000). No real
    annual CTC here is below Rs 1000, so: any value < 1000 is
    treated as Lakhs and multiplied by 100000."""
    if raw in (None, ""):
        return None, "missing"
    try:
        val = float(raw)
    except ValueError:
        return None, "unparseable"
    if val < 1000:
        return round(val * 100000, 2), "converted_from_lakhs"
    return round(val, 2), "already_rupees"


DATE_FORMATS = [
    "%d-%m-%Y",   # 24-07-2026
    "%Y-%m-%d",   # 2026-08-08
    "%d %b %Y",   # 7 Jul 2026
    "%m/%d/%Y",   # 07/13/2026  (US format -- confirmed by a day=13 case)
]


def normalize_date(raw):
    """Tries each known format seen in the 'Applied Date' column
    (4 different formats appear) and returns ISO YYYY-MM-DD."""
    if not raw:
        return None, "missing"
    raw = raw.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d"), fmt
        except ValueError:
            continue
    return None, "unparseable"


def normalize_skills(raw):
    """Comma-split, trim, lowercase, dedupe, sort -- so 'n8n'/'N8N'/'N8n'
    all collapse to one canonical tag."""
    if not raw:
        return []
    parts = [p.strip().lower() for p in raw.split(",") if p.strip()]
    return sorted(set(parts))


def normalize_rate(raw):
    """source2 'rate' mixes hourly ('1415/hr') and monthly ('15k/month')
    figures. Normalizes both to an estimated monthly INR figure using
    an assumption stated in the README: 8 hrs/day x 22 working days/month."""
    if not raw:
        return None, None, None
    raw = raw.strip().lower()
    if raw.endswith("/hr"):
        try:
            hourly = float(raw.replace("/hr", ""))
        except ValueError:
            return raw, None, None
        return raw, "hourly", round(hourly * 8 * 22, 2)
    if raw.endswith("k/month"):
        try:
            k = float(raw.replace("k/month", ""))
        except ValueError:
            return raw, None, None
        return raw, "monthly", round(k * 1000, 2)
    return raw, None, None


def normalize_verified(raw):
    """source3 'Verified' column has Y/N/yes/No/Yes -- collapse to Y/N."""
    if not raw:
        return None
    r = raw.strip().lower()
    if r in ("y", "yes"):
        return "Y"
    if r in ("n", "no"):
        return "N"
    return None
