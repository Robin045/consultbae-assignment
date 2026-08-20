# ConsultBae AI Automation Assignment

Work in progress — Robin's submission for the AI Automation Analyst/Developer
take-home assignment.

## Contents
- `data/` — raw source CSVs as provided
- `db/schema.sql` — SQLite schema for the merged database
- `etl/` — ingestion + entity-resolution pipeline (Task 1)

## Setup & run (Task 1)
```bash
git clone <this-repo>
cd consultbae-assignment
python3 -m etl.run_etl
```
This creates `consultbae.db` in the repo root (gitignored — regenerate
it any time by re-running the command; no external dependencies needed,
just Python 3's standard library).

Expected output:
```
Total unique people after merge : 60
  -> appear in 2+ sources       : 25
  -> appear in only 1 source    : 35
Data issues logged              : 30
```

## Matching strategy
Phone is the match key between the Naukri and CBNexus files (both have
phone); email is the match key between Naukri and the gig-worker file
(both have email). Name is never used as the sole match key — two
different real people share the name "Arjun Mehta" in this dataset
with two different phone numbers, so name-only matching would have
silently merged two distinct people. See `etl/matcher.py`.

## Status
- [x] Task 1 — Merge pipeline
- [ ] Task 2 — No-code automation
- [ ] Task 3 — Audio collection app
- [ ] Task 4 — Data issues report
- [ ] Task 5 — Scale stretch (optional)
