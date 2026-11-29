"""Proves the human-review gates (R1 term sign-off, R2 Controller decision) block what they should.

Works on copies of reference/ in a temporary folder, with obviously fake initials (TEST-PREP, TEST-CTRL).
It never edits reference/ and never records a real sign-off or approval.
Usage: python3 -I work/scripts/review_gate_test.py            (from the project folder; October package)
"""
import csv, json, os, pathlib, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
DEC_COLS = ["finding_key", "period", "customer_internal_id", "customer", "component", "class", "billing_correction_usd",
            "rev_4010_adj_usd", "rev_4000_adj_usd", "reclass_1160_usd", "decision", "approver", "decided_at", "note"]

def engine(ref, exports="source"):
    if shutil.which("node"): cmd = ["node", "app/cli.js", exports, str(ref), "json"]
    elif os.path.exists(JSC): cmd = [JSC, "app/engine.js", "app/cli.js", "--", exports, str(ref), "json"]
    else: sys.exit("Needs node, or macOS (built-in jsc).")
    return json.loads(subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout)

def sign(ref, keys, initials):
    """Set reviewed_by on the given term lines / message rows, as a reviewer would in the app."""
    for name, col in (("contract_terms.csv", "term_line_id"), ("approvals.csv", "message_id")):
        p = ref / name
        with open(p, newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh); rows, cols = list(rd), rd.fieldnames
        for r in rows:
            if r[col] in keys: r["reviewed_by"] = f"{initials} 2026-11-28"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(rows)

def decide(ref, rows):
    with open(ref / "decisions.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, DEC_COLS); w.writeheader(); w.writerows(rows)

def row_for(f, period, decision, approver, **override):
    ra = f.get("revenueAdj") or {}
    r = {"finding_key": f["review"]["key"], "period": period, "customer_internal_id": f["ns"], "customer": f["customer"],
         "component": f["component"], "class": f["class"], "billing_correction_usd": f"{f['billingCorrection'] / 100:.2f}",
         "rev_4010_adj_usd": f"{ra.get('4010', 0) / 100:.2f}", "rev_4000_adj_usd": f"{ra.get('4000', 0) / 100:.2f}",
         "reclass_1160_usd": f"{f.get('reclass', 0) / 100:.2f}", "decision": decision, "approver": approver,
         "decided_at": "2026-11-28", "note": "review gate test"}
    r.update(override); return r

results = []
def expect(name, ok, detail=""):
    results.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))

tmp = pathlib.Path(tempfile.mkdtemp(prefix="review_gate_test_"))
try:
    ref = tmp / "reference"; shutil.copytree(ROOT / "reference", ref)
    base = engine(ref); period = base["summary"]["period"]
    by = lambda r, name: next(f for f in r["findings"] if f["customer"].startswith(name) and f["class"] == "Error")
    chk = lambda r, cid: next(c for c in r["checks"] if c["id"] == cid)
    money = lambda r: {k: r["summary"][k] for k in ("underbilled", "overbilled", "usageRevAdj", "platformRevAdj", "reclassAdj")}
    jsw, cedar = by(base, "Juniper Signal Works"), by(base, "Cedar Harbor Labs")
    jsw_lines = {x["key"] for x in jsw["review"]["relies"]}

    expect("No decisions: every finding that needs action is Pending, every JE is only proposed",
           all(f["review"]["state"] == "Pending" for f in base["findings"] if f["class"] != "Explained")
           and all(j["status"] == "Proposed: needs Controller approval" for j in base["jes"]))

    decide(ref, [row_for(jsw, period, "Approved", "TEST-CTRL")])
    r = engine(ref); f = by(r, "Juniper Signal Works")
    expect("R1 gate: an approval is blocked while the finding's term lines are unreviewed",
           f["review"]["state"] == "Blocked" and "not reviewed" in f["review"]["reason"], f["review"])

    sign(ref, jsw_lines, "TEST-PREP"); decide(ref, [row_for(jsw, period, "Approved", "TEST-PREP")])
    r = engine(ref); f = by(r, "Juniper Signal Works")
    expect("Segregation of duties: the person who reviewed the terms cannot approve the finding",
           f["review"]["state"] == "Blocked" and chk(r, "C20")["status"] == "WARN", f["review"])

    decide(ref, [row_for(jsw, period, "Approved", "TEST-CTRL")])
    r = engine(ref); f = by(r, "Juniper Signal Works")
    jes = [j for j in r["jes"] if j["finding"] == f["id"]]
    expect("Approved: reviewed terms + a different approver + unchanged amounts",
           f["review"]["state"] == "Approved" and jes and all(j["status"].startswith("Approved by TEST-CTRL") for j in jes), f["review"])

    decide(ref, [row_for(jsw, period, "Approved", "TEST-CTRL"),
                 row_for(cedar, period, "Approved", "TEST-CTRL", billing_correction_usd="-3000.00")])
    r = engine(ref); f = by(r, "Cedar Harbor Labs")
    expect("Stale: an approval recorded for a different amount does not count",
           f["review"]["state"] == "Stale" and chk(r, "C21")["status"] == "WARN"
           and all(j["status"] == "Proposed: needs Controller approval" for j in r["jes"] if j["finding"] == f["id"]), f["review"])

    decide(ref, [row_for(jsw, period, "Approved", "TEST-CTRL"),
                 row_for(jsw, period, "Approved", "TEST-CTRL", finding_key=f"{period}|999999|Usage|Error"),
                 row_for(jsw, "2026-09", "Approved", "TEST-CTRL", finding_key="2026-09|437384|Usage|Error")])
    r = engine(ref)
    expect("Orphan: a decision for a finding not in this run is flagged; other months are ignored",
           chk(r, "C21")["status"] == "WARN" and "1 for a finding not in this run" in chk(r, "C21")["detail"], chk(r, "C21"))
    expect("Review never changes a number", money(r) == money(base), (money(r), money(base)))

    # A failed run blocks approval: break_test has 5 injected faults, so its amounts are provisional.
    decide(ref, [row_for(by(engine(ref, "break_test"), "Juniper Signal Works"), period, "Approved", "TEST-CTRL")])
    r = engine(ref, "break_test"); f = by(r, "Juniper Signal Works")
    expect("Not ready: on a run with a failed check, a valid approval is Blocked and no JE or billing document can be posted",
           not r["summary"]["ready"] and f["review"]["state"] == "Blocked" and "Not ready" in f["review"]["reason"]
           and all(x["status"].startswith("Not ready") for x in r["jes"] + r["billingDocs"]), f["review"])

    # R1 scope: the lines that need sign-off are the lines findings rely on, plus every line Claude read.
    need = [k.split("|", 1)[1] for k in base["signoff"]["required"]]
    need.sort(key=lambda k: k in jsw_lines)            # the Juniper lines are already signed above; leave out one that is not
    sign(ref, set(need[1:]), "TEST-PREP"); r = engine(ref)
    expect("R1 scope: one required line left unsigned keeps C11 open", chk(r, "C11")["status"] == "WARN" and r["signoff"]["todo"] == 1, chk(r, "C11"))
    sign(ref, {need[0]}, "TEST-PREP"); r = engine(ref)
    expect(f"R1 scope: signing the {len(need)} required lines (of {base['signoff']['total']}) clears C11",
           chk(r, "C11")["status"] == "PASS" and r["signoff"]["todo"] == 0, chk(r, "C11"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"{sum(results)} of {len(results)} review-gate tests pass")
sys.exit(0 if all(results) else 1)
