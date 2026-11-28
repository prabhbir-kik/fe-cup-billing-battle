"""Gate 1: a second pair of eyes on the extracted reference files (parser and Claude). Run before the engine.

contract_terms.csv : every quote is verbatim in the text extracted from its contract PDF (work/contract_text/);
                     the value appears in its quote as a whole number (for "from X to Y", the value must be Y);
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
# A value counts as "in its quote" only if the quote contains that number as a whole number token
# (so 0.05 does not match the 0 in "$0.16", and 3,000 does not match 30,000).
nums = lambda q: {D(x.replace(",", "")) for x in re.findall(r"(?<![\d.,])\d[\d,]*(?:\.\d+)?", q)}
def in_quote(v, q):
    v = abs(D(v)); x = re.search(r"from (?:USD )?([\d,]+(?:\.\d+)?) to (?:USD )?([\d,]+(?:\.\d+)?)", q)
    if x: return D(x.group(2).replace(",", "")) == v      # a change "from X to Y": the term is the new value Y
    return v in nums(q)
out = []
terms = list(csv.DictReader(open(terms_csv, encoding="utf-8")))
for t in terms:
    q = quote_ok(t["document_id"], t["source_quote"])
    if t["term"] == "platform_annual_fee_increment":
        n = [D(x.replace(",", "")) for x in re.findall(r"USD ([\d,]+)", t["source_quote"])]
        v = len(n) >= 2 and n[1] - n[0] == D(t["value"])
    else:
        v = in_quote(t["value"], t["source_quote"])
    out.append(("contract_terms", t["term_line_id"], q, v))
for r in csv.DictReader(open(register_csv, encoding="utf-8")):
    out.append(("contract_terms", r["document_id"] + ":coverage", any(t["document_id"] == r["document_id"] for t in terms), True))
for a in csv.DictReader(open(approvals_csv, encoding="utf-8")):
    q = quote_ok("billing_followups", a["source_quote"])
    v = (not a["amount_usd"]) or in_quote(a["amount_usd"], a["source_quote"])
    out.append(("approvals", a["message_id"], q, v))
fails = [o for o in out if not (o[2] and o[3])]
with open(out_csv, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["file", "line", "quote_found_in_source", "value_in_quote", "result"])
    for f, line, q, v in out: w.writerow([f, line, q, v, "PASS" if q and v else "FAIL"])
print(f"{len(out)} reference checks, {len(fails)} failures")
for f in fails: print("  FAIL", f)
sys.exit(1 if fails else 0)
