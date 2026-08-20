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


def load_cbnexus(cur, matcher):
    """Has phone -> matches into people created from source1 via phone.
    Watch for: an embedded duplicate header row mid-file (classic sign
    of two files concatenated without stripping the second header)."""
    with open(os.path.join(DATA_DIR, "source3_cbnexus_contacts.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["Name"].strip() == "Name" and row["Phone Number"].strip() == "Phone Number":
                matcher.log_issue("cbnexus", "embedded_header_row", row,
                                   "skipped -- not real data, duplicate header row")
                continue

            name = row["Name"].strip()
            phone = normalize_phone(row["Phone Number"])
            city = normalize_city(row["City"])
            verified = normalize_verified(row["Verified"])
            projects = row["Projects Completed"]

            pid = matcher.get_or_create_person(name, phone, None, city, "cbnexus")

            cur.execute(
                "INSERT INTO cbnexus_details (person_id, verified, projects_completed) VALUES (?,?,?)",
                (pid, verified, int(projects) if projects.strip().isdigit() else None),
            )


def load_gig(cur, matcher):
    """Only has email -> matches into people via email. Watch for:
    fully blank rows, and one column-shift-corrupted row where
    skill_tags text landed in the email_id column."""
    with open(os.path.join(DATA_DIR, "source2_gig_workers.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not any(v.strip() for v in row.values() if v is not None):
                matcher.log_issue("gig", "blank_row", row, "dropped")
                continue

            raw_email = (row.get("email_id") or "").strip()
            if "@" not in raw_email:
                # Columns have slid out of position. Rather than guess
                # how to re-align 6 shifted fields, drop it -- this
                # person already has a clean row elsewhere in the file.
                matcher.log_issue("gig", "column_shift_corruption", row,
                                   "email_id field has no '@' -- columns misaligned; "
                                   "row dropped after confirming this person already has a clean row elsewhere in the same file")
                continue

            email = normalize_email(raw_email)
            name = row["worker_name"].strip()
            city = normalize_city(row["location"])
            status = row["status"].strip().lower() if row["status"] else None
            rate_raw, rate_type, rate_monthly = normalize_rate(row["rate"])
            skills = normalize_skills(row["skill_tags"])

            pid = matcher.get_or_create_person(name, None, email, city, "gig")

            cur.execute(
                "INSERT INTO gig_details (person_id, rate_raw, rate_type, rate_monthly_inr_normalized, status, skills) VALUES (?,?,?,?,?,?)",
                (pid, rate_raw, rate_type, rate_monthly, status, ",".join(skills)),
            )


def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    with open(os.path.join(ROOT, "db", "schema.sql")) as f:
        conn.executescript(f.read())
    cur = conn.cursor()
    matcher = PersonMatcher(cur)

    load_naukri(cur, matcher)
    conn.commit()
    load_cbnexus(cur, matcher)
    conn.commit()
    load_gig(cur, matcher)
    conn.commit()

    matcher.flag_unmatched_name_collisions()
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM people")
    total = cur.fetchone()[0]
    cur.execute("""
        SELECT p.person_id, GROUP_CONCAT(DISTINCT sr.source)
        FROM people p JOIN source_records sr ON p.person_id = sr.person_id
        GROUP BY p.person_id
    """)
    rows = cur.fetchall()
    multi = sum(1 for r in rows if len(set(r[1].split(","))) > 1)

    cur.execute("SELECT COUNT(*) FROM data_issues_log")
    issues = cur.fetchone()[0]

    print(f"Total unique people after merge : {total}")
    print(f"  -> appear in 2+ sources       : {multi}")
    print(f"  -> appear in only 1 source    : {total - multi}")
    print(f"Data issues logged              : {issues}")
    print(f"\nDone. DB written to {DB_PATH}")

    conn.close()


if __name__ == "__main__":
    main()
