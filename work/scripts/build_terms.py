"""Parse the standard order forms into contract_terms.csv rows.

Order forms follow one template, so this deterministic parser reads them from the PDF text.
Amendments are bespoke and are not parsed here: Claude reads each amendment PDF and adds one row
per term it changes, with the sentence quoted verbatim (see .claude/skills/billing-review/SKILL.md).
October's amendment rows are in reference/contract_terms.csv, marked "AI-read from PDF (Claude)".
Usage: python3 -I work/scripts/build_terms.py <text_dir> <contract_register.csv> <out.csv>
"""
import csv, re, sys, pathlib
from decimal import Decimal as D

text_dir, register_csv, out_csv = map(pathlib.Path, sys.argv[1:4])
reg = {r["document_id"]: r for r in csv.DictReader(open(register_csv, encoding="utf-8"))}
cols = ["term_line_id","contract_id","salesforce_account_id","document_id","term","value","unit",
        "effective_from","effective_to_exclusive","billing_frequency","billing_anchor_day",
        "source_page","source_quote","extracted_by","reviewed_by"]
rows = []
def add(doc, term, value, unit, frm, to, quote, by, freq="", anchor=""):
    r = reg[doc]
    rows.append(dict(term_line_id=f"{doc}:{term}:{frm}", contract_id=r["contract_id"],
        salesforce_account_id=r["salesforce_account_id"], document_id=doc, term=term, value=value,
        unit=unit, effective_from=frm, effective_to_exclusive=to, billing_frequency=freq,
        billing_anchor_day=anchor, source_page="1", source_quote=quote, extracted_by=by, reviewed_by=""))

money = lambda s: str(D(s.replace(",", "")))
for p in sorted(text_dir.glob("OF-*.txt")):
    doc, t = p.stem, p.read_text()
    lines = [l.strip() for l in t.splitlines()]
    frm, to = reg[doc]["effective_from"], reg[doc]["effective_to"]  # register intervals are end-exclusive
    q_commit = next(l for l in lines if l.startswith("ANNUAL PLATFORM COMMITMENT"))
    q_fee    = next(l for l in lines if "in advance $" in l)
    q_allow  = next(l for l in lines if "included runs per calendar month" in l)
    q_rate   = next(l for l in lines if "/ excess run" in l)
    flat     = " ".join(lines)
    q_bill   = re.search(r"Platform fees are invoiced[^.]*\.", flat).group(0)
    annual = money(re.search(r"\$([\d,]+\.\d\d)", q_commit).group(1))
    fee    = money(re.search(r"\$([\d,]+\.\d\d)", q_fee).group(1))
    freq   = "annual" if q_fee.startswith("Annual") else "monthly"
    anchor = "15" if "15th" in q_bill else "1"
    by = "template parser (build_terms.py)"
    add(doc, "platform_annual_fee", annual, "USD/year", frm, to, q_commit, by)
    add(doc, "platform_invoice", fee, "USD/invoice", frm, to, f"{q_fee} | {q_bill}", by, freq, anchor)
    add(doc, "usage_allowance", re.search(r"([\d,]+) included", q_allow).group(1).replace(",", ""), "runs/calendar month", frm, to, q_allow, by)
    add(doc, "overage_rate", money(re.search(r"\$([\d.]+)", q_rate).group(1)), "USD/run", frm, to, q_rate, by)

with open(out_csv, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
print(len(rows), "term lines written")
