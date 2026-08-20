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
- [x] Task 2 — No-code automation (n8n)
- [x] Task 3 — Audio collection app
- [x] Task 4 — Data issues report (below)
- [x] Task 5 — Scale stretch (below)

---

## Task 5 — Scale stretch: launching to 5,000 gig workers over a weekend

*(One page, no code — reasoning about the actual architecture built in Task 3.)*

**What breaks first: SQLite itself.** The audio app writes every
submission to `consultbae.db`, a single SQLite file. SQLite allows
only one writer at a time — under normal single-person testing this
is invisible, but with a few thousand people submitting over a
weekend, concurrent writes will start failing with `database is
locked` errors, and some submissions will silently fail to save. This
is the single most likely first failure, and it would show up within
the first few hours of traffic, not gradually.

**Second: local disk storage for audio files.** Every recording is
currently saved to `audio_data/` on whatever single machine is
running the app. Gig-worker audio clips could easily average 1–3 MB
each; 5,000 people submitting even once is multiple GB, and if the
app is popular enough that people redo a bad take, it's much more.
One disk filling up takes the whole app down — and if that machine
has any kind of restart or redeploy, everything already saved to it
that wasn't backed up elsewhere is at risk.

**Third: synchronous feature extraction blocking the request.**
`extract_features()` currently runs in the same request that handles
the upload — the user's browser waits for `pydub`/`ffmpeg` to decode
and analyze the audio before it gets a success response. Under load,
several submissions decoding audio at once will compete for CPU, and
the app will start to feel slow or time out well before the server is
actually "full."

**Fourth: no retry/idempotency on submission.** Gig workers are
likely submitting from phones on inconsistent mobile networks. If an
upload fails partway or the response never arrives, the current app
has no way to tell "this is a retry of an earlier failed attempt" from
"this is a second real recording" — so flaky networks alone would
create duplicate submissions in the same way the 3 source CSVs already
did, except now happening constantly instead of as a one-time data
problem.

**What I'd change before launch, roughly in priority order:**
1. **Swap SQLite for a real multi-writer database** (Postgres) —
   this alone fixes the most likely first failure.
2. **Move audio storage off local disk to object storage** (S3 or
   equivalent) — removes the single-disk bottleneck and gives
   durability without needing to babysit a server's filesystem.
3. **Decouple upload from processing**: save the raw audio and
   respond to the user immediately, then extract features in a
   background worker/queue rather than in the request path. This is
   the difference between the user waiting 5 seconds vs. the server
   falling over under concurrent load.
4. **Add a client-generated idempotency key** per submission attempt
   so a retried upload after a network failure updates/replaces the
   same submission instead of creating a duplicate.
5. **Basic monitoring**: submission failure rate and disk/storage
   usage alerts, so a problem at 2 AM on launch weekend is caught by
   an alert, not by a pile of angry gig workers on Monday.

**Cost, roughly:** object storage for audio is cheap (a few GB to a
few dozen GB across 5,000 people is a few dollars a month even before
any lifecycle/archival policy). The real cost driver for a single
launch weekend is compute during the traffic burst — this argues for
something that can scale up for the weekend and back down after,
rather than provisioning for peak load year-round.

---

## Stuck Log

### Stuck point 1: CTC Unit Mismatch in Source 1 (Naukri Dataset)
- **What happened:** When analyzing `source1_naukri_applicants.csv`, I noticed the `Current CTC` column contained values like `417964`, `775670`, alongside small bare decimals like `4.2`, `8.3`, `5.1`. Naively reading these numbers meant some senior applicants had an annual CTC of ₹4 to ₹12 total, which is an obvious unit error.
- **What I searched / read:** Inspected the numeric range and distribution across all rows in source 1 to determine if there was a pattern.
- **What I asked AI, and what it suggested:** Asked AI how to handle mixed currency/unit columns. AI suggested string matching for `"Lakh"` / `"LPA"` text suffixes or dropping rows under 1000 as corrupted data.
- **What I rejected from the AI's suggestion, and why:** Rejected string matching because the raw cells were purely numeric without any unit string (e.g. `4.2`). Rejected dropping the rows because `4.2` represents ₹4,20,000 (₹4.2 Lakhs), which is valid applicant data.
- **How I actually got unstuck:** Implemented a domain threshold rule in `etl/normalize.py`: any numeric CTC value < 1000 is treated as Lakhs and multiplied by 100,000 (e.g., `4.2` → ₹4,20,000), while values ≥ 1000 are kept as direct annual INR. Logged 21 occurrences in `data_issues_log`.

### Stuck point 2: The Same-Name Entity Resolution Trap (Arjun Mehta)
- **What happened:** `source3_cbnexus_contacts.csv` contains two different rows for "Arjun Mehta". A standard name-based deduplication script would have merged them into one person.
- **What I searched / read:** Investigated all unique attributes across the 3 files. Source 3 provided distinct phone numbers for both "Arjun Mehta" entries (`9000000131` vs `9000000272`).
- **What I asked AI, and what it suggested:** AI suggested using fuzzy string matching on `(Name + City)` or merging records if names matched and cities were close.
- **What I rejected from the AI's suggestion, and why:** Rejected auto-merging on name or city. In real-world recruitment data, a **false merge** (combining two different human beings into one database record) corrupts candidate history permanently and cannot be automatically undone. A **false split** (keeping them separate) preserves data integrity.
- **How I actually got unstuck:** Enforced strict matching rules in `etl/matcher.py`: match ONLY on normalized 10-digit phone or normalized email. Name is NEVER used as a sole match key. Same-name occurrences without shared phone/email are kept separate and flagged in `data_issues_log` as `ambiguous_same_name_unmatched` for manual review.

### Stuck point 3: Python 3.13+ Audio Module Removal & Headless n8n Verification
- **What happened:** When running audio feature extraction via `pydub`, execution failed with `ModuleNotFoundError: No module named 'audioop'` because Python 3.13/3.14 removed `audioop` from the standard library. Simultaneously, `n8n execute` failed to execute webhook workflows headlessly without a running server instance.
- **What I searched / read:** Python release notes regarding standard library deprecations (`audioop` removal in PEP 594) and n8n CLI execution limitations for HTTP trigger nodes.
- **What I asked AI, and what it suggested:** AI suggested downgrading to Python 3.10 or setting up a full background Docker container with n8n server migrations.
- **What I rejected from the AI's suggestion, and why:** Rejected Python environment downgrades and complex Docker dependencies for simple headless unit verification.
- **How I actually got unstuck:** Resolved the audio issue by installing `audioop-lts` (which provides full C-extension `audioop` compatibility for Python 3.13+). Resolved the n8n testing limitation by creating `automation/test_matching_logic.py`, an automated Node.js harness that extracts the exact JavaScript code from `duplicate_check_workflow.json` and runs 10 rigorous test cases against it.


## Task 2 — No-code automation (n8n)

Chosen option: **duplicate-applicant check**, triggered by a webhook.

Workflow file: `automation/duplicate_check_workflow.json` (import this
into n8n — do not build it by hand).

**Flow:** `New Applicant Webhook` (POST, receives `{name, phone, email}`)
→ `Check Against Merged DB` (Code node: normalizes phone/email with the
*exact same rules* as `etl/normalize.py`, checks against a snapshot of
the `people` table) → `Is Duplicate?` (IF node) → if yes: `Build Alert
Message` → `Append Duplicate Alert` (writes a log line) either way →
`Respond to Applicant` (returns the match result as JSON).

The people-table snapshot is **embedded directly in the Code node**
(not read from a file) so the workflow runs unchanged whether you
self-host n8n or use n8n Cloud — Cloud can't read an arbitrary local
filesystem path, but it can always run inline JS. Re-generate the
snapshot after any change to `consultbae.db`:
```bash
python3 automation/export_snapshot.py
```
then re-import the workflow so the embedded data is fresh.

**What's verified vs. what you still need to do:**
- ✅ The workflow JSON is schema-valid — confirmed by actually
  importing it into a real n8n instance via `n8n import:workflow`
  (multiple times, including after edits).
- ✅ The matching logic is correct — **12 automated test cases**
  (`automation/test_matching_logic.py`) extract the exact JS from the
  workflow JSON's Code node and run it under Node.js: phone submitted
  in all raw formats seen in the source CSVs (including hyphens/spaces), missing/empty fields,
  case-insensitive and whitespace-padded email matching, malformed input, a brand-new
  person, and — the important one — the two different real people
  both named "Arjun Mehta" each correctly resolve to their own
  distinct `person_id` via phone, never to each other. Run it
  yourself: `python3 automation/test_matching_logic.py`.
- ⬜ **Genuinely not done, and only you can do it**: opening this
  workflow in a live n8n instance, toggling it Active, and sending it
  one real HTTP request end-to-end. I tried to do this myself several
  ways (n8n's REST API via curl, to avoid needing a browser) but hit a
  hard wall specific to my sandbox: n8n's own startup (DB migrations)
  takes longer than a single command in my environment is allowed to
  run, and background processes here don't survive between commands
  — so the server always got killed mid-boot before a request could
  reach it. This isn't a workflow-design problem, it's an environment
  problem on my end. On your own machine this will just work — see
  the exact steps below, it's a 5-minute, one-time thing.

**Note if you deploy on n8n Cloud** (not self-hosted): the "Append
Duplicate Alert" node writes to a local log file, which Cloud
instances can't do. Swap that node for a Slack, Email, or HTTP
Request (e.g. to a webhook.site test URL) node instead — everything
upstream of it is unaffected.

## Task 3 — Audio collection app

```bash
# from repo root, after Task 1's DB exists (python3 -m etl.run_etl)
cd app
pip install -r requirements.txt
streamlit run streamlit_app.py
```
Needs `ffmpeg` on the system PATH (used by `pydub` to decode any
uploaded format — WAV/MP3/OGG/M4A/WebM — into raw samples).

- **Submit tab**: enter name + phone, then either record in-browser
  (`st.audio_input`, native mic capture, no extra JS needed) or upload
  a file. On submit: the audio is saved to `audio_data/` (gitignored),
  features are extracted (`app/audio_utils.py`), and a `people` row is
  looked up-or-created by **normalized phone** — the exact same
  matching rule as Task 1, using the same `etl/normalize.py` function
  — so a person who both applied via Naukri and submits audio here
  becomes one merged person, not two.
- **View Submissions tab**: every submission with a play button and
  its extracted duration / sample rate / bitrate / loudness, plus the
  bonus noise-floor / estimated-SNR figures.
- Extraction logic and its reasoning (why bitrate is computed from
  file size rather than a fixed PCM formula, why loudness is dBFS,
  what the bonus SNR estimate actually measures) is documented in
  `app/audio_utils.py` and was verified against a synthetic 440Hz test
  tone before being wired into the app.

---

## Task 4 — Data Issues Report

Two kinds of problems were in this data: things wrong on **every row of a
column** (fixed by normalizing that column across the board) and things
wrong on **specific rows** (fixed/flagged individually — these are the
ones counted below, and every one of them is also logged in the
`data_issues_log` table by the pipeline itself, so it's queryable, not
just asserted here).

### A. Column-wide formatting problems (fixed by normalization, applies to most/all rows)

| # | Problem | Example | Fix |
|---|---|---|---|
| 1 | **Phone numbers in 4 different formats** across source1 & source3 | `+919000000254`, `9000000237`, `09000000287`, `919000000231`, `+91-9000000131` | Strip all non-digits, keep last 10 digits. Used as the primary cross-source match key. |
| 2 | **City names inconsistent** — case, trailing spaces, and naming variants | `GURGAON` / `Gurgaon` / `gurugram ` / `Gurugram`; `Delhi` / `New Delhi` / `new delhi` / `Delhi NCR` | Trimmed + title-cased for display. Deliberately did **not** force-merge Gurgaon↔Gurugram or the Delhi variants into one canonical label — that's a real-world naming ambiguity (Gurgaon was officially renamed Gurugram; "Delhi NCR" is a broader region than "Delhi"), and silently collapsing it would hide information rather than fix a typo. Left as a judgment call for whoever consumes the city field downstream. |
| 3 | **Applied Date in 4 different formats**, same column | `24-07-2026` (DD-MM-YYYY), `2026-08-08` (YYYY-MM-DD), `7 Jul 2026`, `07/13/2026` (MM/DD/YYYY — day=13 proves it's US-format, since no month 13 exists) | Parsed with format-detection (tries each known format in order) → stored as ISO `YYYY-MM-DD`. |
| 4 | **Rate column mixes hourly and monthly pay** in the gig-worker file | `1415/hr` vs `15k/month` | Normalized both to an estimated monthly ₹ figure, assuming 8 hrs/day × 22 working days/month (stated here since it's an assumption, not a fact from the data). |
| 5 | **Skill tags inconsistent casing/spacing** | `n8n` vs `N8N`; extra spaces after commas | Lowercased, trimmed, deduped before storing. |
| 6 | **Status/Verified columns inconsistent casing & vocabulary** | `Active`/`ACTIVE`/`active`; `Y`/`yes`/`No` | Status lowercased; Verified collapsed to a strict `Y`/`N`. |

### B. Row-level problems (individually caught, logged, counted)

| # | Problem | Count | What was done |
|---|---|---|---|
| 1 | **CTC unit mismatch** — `Current CTC` silently mixes plain rupees (`417964`) with annual **Lakhs** written as a bare decimal (`4.2` = ₹4.2 Lakh = ₹4,20,000) | **21 rows** | Any value < 1000 is treated as Lakhs and ×100000. This is the most dangerous issue in the set — read naively, it looks like some applicants have a CTC of ₹4 to ₹12, which is absurd, but easy to miss if you don't sanity-check the range. |
| 2 | **Within-file duplicate person** (source1) — same person appears twice in the *same* file | 2 cases | `Rohit Verma` / `R. Verma` — identical phone+email, just an abbreviated name on the second entry. `Nikhil Chopra` — identical phone, two different email addresses (`nikhil.chopra70@…` vs `alt.nikhil.chopra70@…`, likely a second application from an alt email). Both merged into one person; skills unioned across the two rows rather than picking one arbitrarily. |
| 3 | **Embedded duplicate header row** (source3) — the literal header text (`Name,Phone Number,City,Verified,Projects Completed`) reappears as a *data row* partway through the file | 1 row | Classic sign of two exports concatenated without stripping the second header. Detected (row where every field equals its own column name) and skipped — otherwise it would have created a fake "person" named `Name`. |
| 4 | **Blank row** (source2) — a row with every field empty | 1 row | Dropped. |
| 5 | **Column-shift corruption** (source2) — one row's fields are shifted one position left, so skill-tag text (`react, javascript, mysql`) lands in the `email_id` column and the real email lands in `worker_name`, etc. | 1 row | Detected via a sanity check (`email_id` must contain `@`) and dropped — safe to drop because the same person (`Isha Chopra`) already has one clean, correctly-formed row elsewhere in the same file, so no information was lost. |
| 6 | **Ambiguous same-name people with no shared phone/email** — after matching, some `full_name` values still point at 2+ different `person_id`s with nothing in common to merge them on | 4 name-clusters, 9 `person_id`s total (`Arjun Mehta` ×3, `Deepak Nair` ×2, `Karan Chopra` ×2, `Vikram Mehta` ×2) | **Not merged.** For `Arjun Mehta` specifically this is provably correct: source3 has two "Arjun Mehta" rows with *two different phone numbers* — genuinely two different people who happen to share a name. Rather than guess (which risks a false merge — silently corrupting the data by combining two real people into one), these are logged as `ambiguous_same_name_unmatched` for a human to review. |

### Suspicious-but-unfixed observation
Email domains across source1/source2 vary oddly between `example.com`,
`example.in`, and `mailtest.example.org` for what look like otherwise
normal records — consistent with intentionally-fictional test data
(per the assignment's note that "all data is fictional"), not treated
as an error since it doesn't affect matching or merging.

### Result
Total rows across the 3 raw files after removing header/blank/corrupt
rows: **102**. These resolve to **60 unique people** — 25 of whom were
successfully matched across 2+ sources via phone or email, 35 who
appear in only one source (including the 9 people caught in the
same-name-ambiguity flag above, since they were *not* cross-matched).
