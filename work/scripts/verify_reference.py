"""Second pair of eyes on the AI-read reference files. Run before the engine.

contract_terms.csv : every quote is verbatim in its contract PDF; the value appears in its quote;
                     every contract-register document has term lines.
approvals.csv      : every quote is verbatim in billing_followups.pdf; any stated amount appears in the quote.
Writes outputs/reference_verification.csv and exits non-zero on any failure.
"""
import csv, re, sys, pathlib
from decimal import Decimal as D
text_dir, register_csv, terms_csv, approvals_csv, out_csv = map(pathlib.Path, sys.argv[1:6])
norm = lambda s: re.sub(r"\s+", " ", s).strip()
load = lambda p: norm(re.sub(r"-[ \t]*\n[ \t]*", "-", p.read_text()))   # rejoin words hyphenated across PDF line breaks
texts = {p.stem: load(p) for p in text_dir.rglob("*.txt")}
quote_ok = lambda doc, q: all(norm(part) in texts.get(doc, "") for part in q.split(" | "))
def forms(v):
    v = abs(D(v)); return {f"{v:,.2f}", f"{v:,.0f}", f"{v:.2f}", f"{v:.0f}", str(v)}
out = []
terms = list(csv.DictReader(open(terms_csv, encoding="utf-8")))
for t in terms:
    q = quote_ok(t["document_id"], t["source_quote"])
    if t["term"] == "platform_annual_fee_increment":
        n = [D(x.replace(",", "")) for x in re.findall(r"USD ([\d,]+)", t["source_quote"])]
        v = len(n) >= 2 and n[1] - n[0] == D(t["value"])
    else:
        v = any(f in t["source_quote"] for f in forms(t["value"]))
    out.append(("contract_terms", t["term_line_id"], q, v))
for r in csv.DictReader(open(register_csv, encoding="utf-8")):
    out.append(("contract_terms", r["document_id"] + ":coverage", any(t["document_id"] == r["document_id"] for t in terms), True))
for a in csv.DictReader(open(approvals_csv, encoding="utf-8")):
    q = quote_ok("billing_followups", a["source_quote"])
    v = (not a["amount_usd"]) or any(f in a["source_quote"] for f in forms(a["amount_usd"]))
    out.append(("approvals", a["message_id"], q, v))
fails = [o for o in out if not (o[2] and o[3])]
with open(out_csv, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["file", "line", "quote_found_in_source", "value_in_quote", "result"])
    for f, line, q, v in out: w.writerow([f, line, q, v, "PASS" if q and v else "FAIL"])
print(f"{len(out)} reference checks, {len(fails)} failures")
for f in fails: print("  FAIL", f)
sys.exit(1 if fails else 0)
