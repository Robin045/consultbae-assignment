-- ConsultBae merged database schema
-- people = deduped master table. source_records keeps provenance
-- (which raw row from which source became which person, and how it matched)
-- so every merge decision is auditable, not a black box.

DROP TABLE IF EXISTS people;
DROP TABLE IF EXISTS naukri_details;
DROP TABLE IF EXISTS gig_details;
DROP TABLE IF EXISTS cbnexus_details;
DROP TABLE IF EXISTS source_records;
DROP TABLE IF EXISTS data_issues_log;
DROP TABLE IF EXISTS audio_submissions;

CREATE TABLE people (
    person_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT,
    phone         TEXT,          -- normalized 10-digit, may be NULL
    email         TEXT,          -- normalized lowercase, may be NULL
    city          TEXT,
    created_from  TEXT           -- which source first created this row
);

CREATE TABLE source_records (
    record_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id         INTEGER REFERENCES people(person_id),
    source             TEXT,      -- 'naukri' | 'gig' | 'cbnexus'
    raw_name           TEXT,
    raw_phone          TEXT,
    raw_email          TEXT,
    raw_city           TEXT,
    match_method       TEXT,      -- 'phone' | 'email' | 'new'
    match_confidence   TEXT       -- 'high' | 'low'
);

CREATE TABLE naukri_details (
    person_id               INTEGER REFERENCES people(person_id),
    experience_years        REAL,
    current_ctc_annual_inr  REAL,
    ctc_normalization_note  TEXT,
    applied_date            TEXT,
    skills                  TEXT
);

CREATE TABLE gig_details (
    person_id                    INTEGER REFERENCES people(person_id),
    rate_raw                     TEXT,
    rate_type                    TEXT,
    rate_monthly_inr_normalized  REAL,
    status                       TEXT,
    skills                       TEXT
);

CREATE TABLE cbnexus_details (
    person_id            INTEGER REFERENCES people(person_id),
    verified              TEXT,
    projects_completed    INTEGER
);

CREATE TABLE data_issues_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source        TEXT,
    issue_type    TEXT,
    raw_snippet   TEXT,
    resolution    TEXT
);

-- Task 3 (audio app) writes here
CREATE TABLE audio_submissions (
    submission_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id         INTEGER REFERENCES people(person_id),
    name              TEXT,
    phone             TEXT,
    file_path         TEXT,
    duration_sec      REAL,
    sample_rate_hz    INTEGER,
    bitrate_kbps      REAL,
    loudness_db       REAL,
    noise_floor_db    REAL,       -- bonus: rough noise-floor estimate
    estimated_snr_db  REAL,       -- bonus: loudness - noise_floor
    submitted_at      TEXT
);
