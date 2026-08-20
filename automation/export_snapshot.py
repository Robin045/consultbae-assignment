"""Re-run this whenever consultbae.db changes, to refresh the snapshot
the n8n workflow's Code node checks new applicants against."""
import sqlite3, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
conn = sqlite3.connect(os.path.join(ROOT, "consultbae.db"))
cur = conn.cursor()
cur.execute("SELECT person_id, full_name, phone, email FROM people")
data = [{"person_id": r[0], "full_name": r[1], "phone": r[2], "email": r[3]} for r in cur.fetchall()]
with open(os.path.join(ROOT, "automation", "people_snapshot.json"), "w") as f:
    json.dump(data, f, indent=2)
print(f"{len(data)} people exported to automation/people_snapshot.json")
