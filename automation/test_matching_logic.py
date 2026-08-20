"""
Tests the exact JavaScript embedded in automation/duplicate_check_workflow.json's
"Check Against Merged DB" Code node -- extracted live from the JSON (not a
copy pasted elsewhere), then run under Node.js with a battery of real
cases pulled from the actual merged dataset.

Why this exists: n8n's own CLI (`n8n execute`) cannot run Webhook-triggered
workflows headlessly -- it requires either the UI or a live HTTP call to a
running instance. This test proves the DECISION LOGIC is correct without
needing either, and it will catch a regression immediately if the workflow
JSON is ever edited and the code inside it breaks.

Run: python3 automation/test_matching_logic.py
Requires: node (v14+) on PATH.
"""
import json
import subprocess
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def extract_code_node(node_name):
    with open(os.path.join(ROOT, "automation", "duplicate_check_workflow.json")) as f:
        workflow = json.load(f)
    for node in workflow["nodes"]:
        if node["name"] == node_name:
            return node["parameters"]["jsCode"]
    raise ValueError(f"Node '{node_name}' not found in workflow JSON")


TEST_CASES = [
    # (description, input dict, expected is_duplicate, expected matched_via, expected matched_person_id or None)
    ("Phone with +91 prefix matches existing person (Tanvi Gupta, id=1)",
     {"name": "Tanvi Gupta", "phone": "+919000000254", "email": "x@x.com"}, True, "phone", 1),
    ("Phone with leading 0 matches same person",
     {"name": "Tanvi Gupta", "phone": "09000000254", "email": "x@x.com"}, True, "phone", 1),
    ("Phone with bare 91 prefix matches same person",
     {"name": "Tanvi Gupta", "phone": "919000000254", "email": "x@x.com"}, True, "phone", 1),
    ("Bare 10-digit phone matches same person",
     {"name": "Tanvi Gupta", "phone": "9000000254", "email": "x@x.com"}, True, "phone", 1),
    ("Phone with hyphens and spaces (+91-90000-00254) matches same person",
     {"name": "Tanvi Gupta", "phone": "+91-90000-00254", "email": "nomatch@x.com"}, True, "phone", 1),
    ("No phone or email at all -> no match",
     {"name": "Nobody"}, False, None, None),
    ("Empty string phone/email -> no match",
     {"name": "Nobody", "phone": "", "email": ""}, False, None, None),
    ("Email matched case-insensitively with whitespace",
     {"name": "Arjun Mehta", "phone": "1234567890", "email": "  Arjun.Mehta77@MailTest.Example.ORG  "}, True, "email", 46),
    ("Email uppercase and trimmed matches existing person (Tanvi Gupta)",
     {"name": "Tanvi", "phone": "", "email": "  TANVI.GUPTA31@EXAMPLE.COM  "}, True, "email", 1),
    ("Same-name trap: the OTHER Arjun Mehta's phone must resolve to the OTHER person",
     {"name": "Arjun Mehta", "phone": "9000000272", "email": "totally.different@x.com"}, True, "phone", 41),
    ("Malformed short phone -> no crash, no match",
     {"name": "Test", "phone": "123", "email": "nomatch@x.com"}, False, None, None),
    ("Genuinely new person -> no match",
     {"name": "Zoya Kapoor", "phone": "9111111111", "email": "zoya.kapoor@newmail.com"}, False, None, None),
]



def run_case(js_code, input_dict):
    node_script = f"""
const fn = new Function('items', {json.dumps(js_code)});
const items = [{{ json: {{ body: {json.dumps(input_dict)} }} }}];
console.log(JSON.stringify(fn(items)[0].json));
"""
    result = subprocess.run(["node", "-e", node_script], capture_output=True, text=True, timeout=10)
    if result.returncode != 0:
        raise RuntimeError(f"Node execution failed: {result.stderr}")
    return json.loads(result.stdout.strip())


def main():
    js_code = extract_code_node("Check Against Merged DB")
    passed, failed = 0, 0
    for desc, input_dict, exp_dup, exp_via, exp_id in TEST_CASES:
        out = run_case(js_code, input_dict)
        ok = (out["is_duplicate"] == exp_dup and out["matched_via"] == exp_via
              and out["matched_person_id"] == exp_id)
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        else:
            failed += 1
        print(f"[{status}] {desc}")
        if not ok:
            print(f"       expected: is_duplicate={exp_dup} via={exp_via} id={exp_id}")
            print(f"       got:      is_duplicate={out['is_duplicate']} via={out['matched_via']} id={out['matched_person_id']}")

    print(f"\n{passed}/{len(TEST_CASES)} passed, {failed} failed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
