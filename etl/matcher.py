"""
Entity resolution logic — the heart of Task 1.

MATCHING STRATEGY:
  - Phone number is the PRIMARY match key between source1 <-> source3
    (both have phone). Normalized to last 10 digits.
  - Email is the PRIMARY match key between source1 <-> source2
    (both have email). Normalized to lowercase + trimmed.
  - Name is NEVER used as a sole match key. Two different real people
    can share a name (proven in this data: two "Arjun Mehta" records
    in source3 with two different phone numbers). Matching on name
    alone risks a FALSE MERGE, which silently corrupts data -- far
    worse than a false split (a duplicate that can be caught and
    fixed later). No phone/email match = no merge; a new person row
    is created and same-name collisions are flagged for review
    instead of silently resolved.
"""


class PersonMatcher:
    def __init__(self, cursor):
        self.cur = cursor
        self.by_phone = {}   # normalized phone -> person_id
        self.by_email = {}   # normalized email -> person_id

    def log_issue(self, source, issue_type, raw_snippet, resolution):
        self.cur.execute(
            "INSERT INTO data_issues_log (source, issue_type, raw_snippet, resolution) VALUES (?,?,?,?)",
            (source, issue_type, str(raw_snippet)[:300], resolution),
        )

    def get_or_create_person(self, name, phone, email, city, source):
        """Looks up by phone first, then email. Only creates a new
        person if neither matches -- never guesses by name alone."""
        person_id = None
        match_method = "new"
        if phone and phone in self.by_phone:
            person_id = self.by_phone[phone]
            match_method = "phone"
        elif email and email in self.by_email:
            person_id = self.by_email[email]
            match_method = "email"

        if person_id is None:
            self.cur.execute(
                "INSERT INTO people (full_name, phone, email, city, created_from) VALUES (?,?,?,?,?)",
                (name, phone, email, city, source),
            )
            person_id = self.cur.lastrowid
        else:
            # backfill phone/email onto the existing person if this
            # source supplies one the person record didn't have yet
            if phone:
                self.cur.execute("UPDATE people SET phone = COALESCE(phone, ?) WHERE person_id = ?", (phone, person_id))
            if email:
                self.cur.execute("UPDATE people SET email = COALESCE(email, ?) WHERE person_id = ?", (email, person_id))

        if phone:
            self.by_phone[phone] = person_id
        if email:
            self.by_email[email] = person_id

        confidence = "high" if match_method != "new" else "n/a"
        self.cur.execute(
            "INSERT INTO source_records (person_id, source, raw_name, raw_phone, raw_email, raw_city, match_method, match_confidence) VALUES (?,?,?,?,?,?,?,?)",
            (person_id, source, name, phone, email, city, match_method, confidence),
        )
        return person_id

    def flag_unmatched_name_collisions(self):
        """Post-pass: find people who share a full_name but were never
        merged (no shared phone/email). These are genuinely ambiguous
        -- could be one real person split across sources with no
        shared key, or two different people who happen to share a
        name. We surface them for manual review rather than guessing."""
        self.cur.execute(
            "SELECT full_name, GROUP_CONCAT(person_id) FROM people GROUP BY full_name HAVING COUNT(*) > 1"
        )
        for full_name, ids in self.cur.fetchall():
            self.log_issue(
                "cross-source", "ambiguous_same_name_unmatched",
                f"'{full_name}' -> person_ids {ids}",
                "kept as separate people (no shared phone/email found) -- flagged for manual review, NOT auto-merged to avoid false-merge risk",
            )
