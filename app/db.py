"""
DB helpers for the Task 3 audio app. Writes into the SAME consultbae.db
that Task 1's ETL produces (see db/schema.sql, audio_submissions table),
using the same phone-normalization + phone-as-match-key logic as
etl/matcher.py, so a person who submits audio here and also appears in
one of the 3 source CSVs becomes one merged person, not a duplicate.
"""
import os
import sqlite3
import sys
from datetime import datetime

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP_DIR)
sys.path.insert(0, ROOT)

from etl.normalize import normalize_phone  # reuse the exact same phone normalizer as Task 1

DB_PATH = os.path.join(ROOT, "consultbae.db")
AUDIO_DIR = os.path.join(ROOT, "audio_data")
os.makedirs(AUDIO_DIR, exist_ok=True)


def get_connection():
    if not os.path.exists(DB_PATH):
        # DB not built yet -- create it from schema.sql so the app is
        # usable even before running Task 1's ETL
        conn = sqlite3.connect(DB_PATH)
        with open(os.path.join(ROOT, "db", "schema.sql")) as f:
            conn.executescript(f.read())
        conn.commit()
        return conn
    return sqlite3.connect(DB_PATH)


def find_or_create_person(conn, name, raw_phone):
    """Same phone-first matching rule as Task 1: look up by normalized
    phone; only create a new person if no existing person has that
    phone number."""
    phone = normalize_phone(raw_phone)
    cur = conn.cursor()
    if phone:
        cur.execute("SELECT person_id FROM people WHERE phone = ?", (phone,))
        row = cur.fetchone()
        if row:
            return row[0], phone
    cur.execute(
        "INSERT INTO people (full_name, phone, email, city, created_from) VALUES (?,?,?,?,?)",
        (name, phone, None, None, "audio_app"),
    )
    conn.commit()
    return cur.lastrowid, phone


def save_submission(conn, person_id, name, phone, file_path, features):
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO audio_submissions
           (person_id, name, phone, file_path, duration_sec, sample_rate_hz,
            bitrate_kbps, loudness_db, noise_floor_db, estimated_snr_db, submitted_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (person_id, name, phone, file_path,
         features["duration_sec"], features["sample_rate_hz"],
         features["bitrate_kbps"], features["loudness_db"],
         features["noise_floor_db"], features["estimated_snr_db"],
         datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    return cur.lastrowid


def list_submissions(conn):
    cur = conn.cursor()
    cur.execute(
        """SELECT submission_id, name, phone, file_path, duration_sec,
                  sample_rate_hz, bitrate_kbps, loudness_db, noise_floor_db,
                  estimated_snr_db, submitted_at
           FROM audio_submissions ORDER BY submission_id DESC"""
    )
    return cur.fetchall()
