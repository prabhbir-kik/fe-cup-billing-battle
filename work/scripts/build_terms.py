"""Draft reference/contract_terms.csv from the contract PDFs' extracted text.

Order forms follow one template, so a deterministic parser reads them.
Amendments are bespoke; their rows are written below by hand from the PDF text
(AI-read, quote copied verbatim) and must be reviewed before use.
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

ai = "AI-read from PDF (Claude); quote verbatim"
# AM-OF-2026-157 Cedar Harbor Labs: changes the allowance only.
add("AM-OF-2026-157", "usage_allowance", "45000", "runs/calendar month", "2026-10-16", "2027-09-01",
    "Monthly included workflow runs increase from 30,000 to 45,000 effective October 16, 2026 at 00:00 America/Denver.", ai)
# AM-OF-2026-164 Meridian Process Systems: platform upgrade.
add("AM-OF-2026-164", "platform_annual_fee_increment", "12000.00", "USD/year", "2026-10-16", "2027-09-01",
    "Annual platform subscription rate increases from USD 48,000 to USD 60,000 effective October 16, 2026 at 00:00 America/Denver, for the remainder of the original term.", ai)
add("AM-OF-2026-164", "platform_invoice", "5000.00", "USD/invoice", "2026-11-01", "2027-09-01",
    "Monthly platform invoices are USD 5,000.00 from November 2026 through August 2027.", ai, "monthly", "1")
add("AM-OF-2026-164", "platform_one_time_charge", "526.03", "USD", "2026-10-16", "2026-11-01",
    "October upgrade catch-up: USD 526.03, using USD 12,000 x 16 / 365, rounded half up. This additional October-service charge may be invoiced separately.", ai)
add("AM-OF-2026-164", "platform_one_time_charge", "-5.48", "USD", "2027-08-01", "2027-09-01",
    "The final platform invoice includes a USD 5.48 credit to reconcile the monthly billing convention to that amount.", ai)

with open(out_csv, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
print(len(rows), "term lines written")
