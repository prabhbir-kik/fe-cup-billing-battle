"""Independent recompute (the second pair of eyes on the engine's math).

Reads the source CSVs and the contract and message text extracted from the PDFs (work/contract_text/,
work/source_text/). It does NOT use app/engine.js or reference/contract_terms.csv.
Written separately, in Python with Decimal, and compared number by number to outputs/results.json.
The period and close cutoff come from run_config.json. The contract-text rules cover this package's wording: the
order-form template, two amendment sentences (an allowance change, a platform-rate change), one amendment per customer,
and the Controller's approval sentence. Other wording is reported as "no recompute rule"; the numbers it affects differ,
so the run stops until someone adds a rule here.
Usage: python3 -I oracle_check.py <exports_dir> <pdf_text_dir> <results.json> <out.csv> <run_config.json>
"""
import csv, json, re, sys, pathlib, collections, calendar
from decimal import Decimal as D, ROUND_HALF_UP
from datetime import date, datetime, timedelta
src, txt, res_path, out_path, cfg_path = map(pathlib.Path, sys.argv[1:6])
rd = lambda f: list(csv.DictReader(open(src / f, encoding="utf-8")))
H = lambda x, q="0.01": D(x).quantize(D(q), ROUND_HALF_UP)
cfg = json.load(open(cfg_path))
y, m = map(int, cfg["period"].split("-"))
M0 = date(y, m, 1); M1 = date(y + m // 12, m % 12 + 1, 1)
CUT = datetime.fromisoformat(cfg["cutoff"])
DAYS = (M1 - M0).days
GL_PERIOD = f"{calendar.month_abbr[m]} {y}"          # NetSuite posting period label, e.g. "Oct 2026"
MONTH = calendar.month_name[m]                       # as written in the Controller's messages
d = date.fromisoformat
overlap = lambda a0, a1, b0, b1: max(0, (min(a1, b1) - max(a0, b0)).days)   # end-exclusive intervals

sf = rd("salesforce_accounts.csv"); reg = rd("contract_register.csv")
docs = {p.stem: re.sub(r"\s+", " ", p.read_text()) for p in txt.rglob("*.txt")}
of = {r["salesforce_account_id"]: r for r in reg if r["document_type"] == "order_form"}
am = {r["salesforce_account_id"]: r for r in reg if r["document_type"] == "amendment"}
multi = [s for s, n in collections.Counter(r["salesforce_account_id"] for r in reg if r["document_type"] == "amendment").items() if n > 1]
no_rule = []                                                             # amendment documents whose wording no rule below reads
num = lambda s: D(s.replace(",", ""))

def contract(sid):
    o = of[sid]; t = docs[o["document_id"]]
    t0, t1 = d(o["effective_from"]), d(o["effective_to"])              # register service term, end-exclusive
    allow = num(re.search(r"([\d,]+) included runs", t).group(1))
    k = dict(rate=D(re.search(r"\$([\d.]+) / excess run", t).group(1)),
             annual=num(re.search(r"COMMITMENT \$([\d,]+\.\d\d)", t).group(1)),
             active=overlap(t0, t1, M0, M1))
    allow_days = allow * k["active"]                                    # day-weighted allowance numerator
    if sid in am:
        a = docs[am[sid]["document_id"]]; e0 = d(am[sid]["effective_from"]); e1 = d(am[sid]["effective_to"] or o["effective_to"])
        before, after = overlap(t0, e0, M0, M1), overlap(e0, min(e1, t1), M0, M1)
        x = re.search(r"increase from ([\d,]+) to ([\d,]+) effective", a)
        if x: allow_days = num(x.group(1)) * before + num(x.group(2)) * after
        y = re.search(r"increases from USD ([\d,]+) to USD ([\d,]+) effective", a)
        if y: k["increment"] = (num(y.group(2)) - num(y.group(1)), after)
        if not (x or y): no_rule.append(am[sid]["document_id"])
    k["allow"] = int(H(allow_days / DAYS, "1"))                         # rounded once, half up
    return k

verified = {s["AccountId"] for s in sf}
pam = {r["product_account_id"]: r for r in rd("product_account_mapping.csv")}
use = {}
for r in rd("product_usage.csv"):
    use.setdefault(r["record_id"], r)                                   # first copy of a repeated record_id
units = collections.Counter(); unver = collections.Counter()
for r in use.values():
    sd = d(r["service_date"]); p = pam.get(r["product_account_id"], {})
    if not (M0 <= sd < M1 and datetime.fromisoformat(r["ingested_at"]) <= CUT and r["record_status"] == "active"): continue
    owner = p.get("salesforce_account_id", "")
    if owner in verified and d(p["effective_from"]) <= sd < d(p["effective_to"] or "9999-12-31"): units[owner] += int(r["units"])
    elif owner not in verified: unver[r["product_account_id"]] += int(r["units"])
has_pa = {p["salesforce_account_id"] for p in pam.values() if p["salesforce_account_id"] in verified}

inv = {i["id"]: i for i in rd("stripe_invoices.csv") if datetime.fromisoformat(i["created"]) <= CUT}
lines = {l["id"]: l for l in rd("stripe_invoice_lines.csv")}
cn = {n["id"]: n for n in rd("stripe_credit_notes.csv") if n["status"] == "issued" and datetime.fromisoformat(n["created"]) <= CUT}
cnl = rd("stripe_credit_note_lines.csv")
msgs = docs["billing_followups"]
appr = {x.group(1): D(x.group(2)) for x in re.finditer(rf"Approved: reduce (.+?) {MONTH} usage consideration by USD ([\d.]+)", msgs)}
gl = [g for g in rd("netsuite_gl_detail.csv") if datetime.fromisoformat(g["Created At"]) <= CUT]
ob = {(o["Customer Internal ID"], o["Account Number"]): D(o["Debit Balance"]) - D(o["Credit Balance"]) for o in rd("netsuite_opening_balances.csv")}
def glsum(ns, acct, memo=None):
    return sum((D(g["Debit"]) - D(g["Credit"]) for g in gl if g["Customer Internal ID"] == ns and g["Account Number"] == acct
                and g["Posting Period"] == GL_PERIOD and (memo is None or memo(g["Memo"]))), D(0))

res = json.load(open(res_path)); grid = {g["sf"]: g for g in res["grid"]}
rows, bad = [], 0
def cmp(cust, field, mine, theirs, numeric=True):
    global bad
    ok = (D(mine) == D(theirs)) if numeric else (str(mine) == str(theirs)); bad += not ok
    rows.append([cust, field, str(mine), str(theirs), "AGREE" if ok else "DIFFER"])
for s in sf:
    sid, ns, name, stripe = s["AccountId"], s["NetSuiteCustomerInternalId__c"], s["AccountName"], s["StripeCustomerId__c"]
    k = contract(sid); g = grid[sid]
    billed = sum((D(l["amount"]) / 100 for l in lines.values() if l["invoice_id"] in inv and inv[l["invoice_id"]]["customer_id"] == stripe
                  and l["product_id"] == "prod_workflow_run" and l["period_start"].startswith(M0.isoformat()) and l["period_end"].startswith(M1.isoformat())), D(0))
    credit = sum((D(l["amount"]) / 100 for l in cnl if l["credit_note_id"] in cn and cn[l["credit_note_id"]]["customer_id"] == stripe
                  and lines.get(l["invoice_line_item_id"], {}).get("product_id") == "prod_workflow_run"
                  and d(l["service_start"][:10]) < M1 and M0 < d(l["service_end_exclusive"][:10])), D(0))
    rev = H(k["annual"] * k["active"] / 365) + (H(k["increment"][0] * k["increment"][1] / 365) if "increment" in k else 0)
    glrev = -glsum(ns, "4000")
    under = ob[(ns, "2200")] + ob[(ns, "1160")] + glsum(ns, "2200", memo=lambda x: "contract asset" not in x) + (rev - glrev)
    checks = [("allowance", k["allow"], g["usage"]["allowance"]),
              ("billed usage (net)", billed - credit, D(g["usage"]["billedNet"]) / 100), ("GL 4010", -glsum(ns, "4010"), D(g["usage"]["accrC"]) / 100),
              ("expected platform revenue", rev, D(g["platform"]["expRev"]) / 100), ("GL 4000", glrev, D(g["platform"]["glRev"]) / 100),
              ("target 1160", max(D(0), under), D(g["platform"]["target1160"]) / 100)]
    if sid in has_pa:
        u = units[sid]; exp = H(max(0, u - k["allow"]) * k["rate"]) - appr.get(name.replace(", Inc.", ""), D(0))
        checks[:0] = [("usage runs", u, g["usage"]["units"])]
        checks[2:2] = [("expected usage (net)", exp, D(g["usage"]["expNet"]) / 100)]
    else:   # no verified product account: usage is unknown, not zero
        cmp(name, "usage status", "Not measurable", g["status"]["usage"], numeric=False)
    for field, mine, theirs in checks:
        cmp(name, field, mine, theirs)
open_ws = {f["customer"].replace("Unverified workspace ", ""): f for f in res["findings"] if f["customer"].startswith("Unverified workspace ")}
for pa, u in sorted(unver.items()):
    f = open_ws.get(pa)
    cmp(f"Unverified {pa}", "unverified runs", u, f["title"].split(" runs")[0].replace(",", "") if f else "missing", numeric=bool(f))
with open(out_path, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["customer", "field", "oracle (Python)", "engine (JS)", "result"]); w.writerows(rows)
for doc in sorted(set(no_rule)):
    print(f"   no recompute rule for the wording of {doc}; add one to work/scripts/oracle_check.py")
if multi:
    print(f"   {len(multi)} customer(s) have more than one amendment; this recompute reads one per customer")
print(f"{len(rows)} numbers compared; {bad} differ")
diff = [r for r in rows if r[-1] != "AGREE"]
for c, field, mine, theirs, _ in diff[:20]:
    print(f"   {c} · {field} · oracle {mine} vs engine {theirs}")
if len(diff) > 20:
    print(f"   … and {len(diff) - 20} more (all differences are in {out_path})")
sys.exit(1 if bad else 0)
