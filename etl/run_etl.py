"""
ConsultBae Assignment — Task 1: Merge
======================================
Ingests all 3 source CSVs into one SQLite DB (db/schema.sql), resolving
the same real person across files into a single `people` row.
See etl/matcher.py for the matching strategy.

Run: python3 etl/run_etl.py   (from repo root)
"""
import csv
import sqlite3
import os

from etl.normalize import (
    normalize_phone, normalize_email, normalize_city, normalize_ctc,
    normalize_date, normalize_skills, normalize_rate, normalize_verified,
)
from etl.matcher import PersonMatcher

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "consultbae.db")
DATA_DIR = os.path.join(ROOT, "data")


def load_naukri(cur, matcher):
    """Loaded FIRST: richest fields, seeds both the phone and email
    indexes for the other two sources to match against."""
    seen_phones = set()  # catches within-file exact duplicates
    with open(os.path.join(DATA_DIR, "source1_naukri_applicants.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = row["Full Name"].strip()
            phone = normalize_phone(row["Phone"])
            email = normalize_email(row["Email"])
            city = normalize_city(row["City"])

            if phone and phone in seen_phones:
                matcher.log_issue("naukri", "within_file_duplicate_person",
                                   f"{name} / {row['Phone']} / {email}",
                                   "same phone already seen in this file -- merged into existing person, skills unioned")
            seen_phones.add(phone)

            pid = matcher.get_or_create_person(name, phone, email, city, "naukri")

            ctc_val, ctc_note = normalize_ctc(row["Current CTC"])
            if ctc_note == "converted_from_lakhs":
                matcher.log_issue("naukri", "ctc_unit_mismatch", f"{name}: raw='{row['Current CTC']}'",
                                   f"value < 1000 assumed to be Lakhs -> converted to Rs {ctc_val}")
            date_val, _ = normalize_date(row["Applied Date"])
            skills = normalize_skills(row["Skills"])

            cur.execute("SELECT skills FROM naukri_details WHERE person_id = ?", (pid,))
            existing = cur.fetchone()
            if existing:
                merged = sorted(set(existing[0].split(",")) | set(skills)) if existing[0] else skills
                cur.execute("UPDATE naukri_details SET skills = ? WHERE person_id = ?", (",".join(merged), pid))
            else:
                cur.execute(
                    "INSERT INTO naukri_details (person_id, experience_years, current_ctc_annual_inr, ctc_normalization_note, applied_date, skills) VALUES (?,?,?,?,?,?)",
                    (pid, float(row["Experience (Years)"]) if row["Experience (Years)"] else None,
                     ctc_val, ctc_note, date_val, ",".join(skills)),
                )
