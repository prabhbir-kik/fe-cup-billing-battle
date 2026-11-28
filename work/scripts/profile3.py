import csv, sys, collections
from decimal import Decimal as D, ROUND_HALF_UP
src = sys.argv[1]
def rd(f):
    with open(f"{src}/{f}", newline='', encoding='utf-8') as fh: return list(csv.DictReader(fh))
sf = rd("salesforce_accounts.csv"); pam = rd("product_account_mapping.csv")
u = rd("product_usage.csv"); inv = rd("stripe_invoices.csv"); il = rd("stripe_invoice_lines.csv")
gl = rd("netsuite_gl_detail.csv")
# terms (from PDFs, keyed by NS id)
T = {}
import re, pathlib
for p in pathlib.Path(sys.argv[2]).glob("OF-*.txt"):
    t = p.read_text()
    allow = int(re.search(r"([\d,]+) included runs", t).group(1).replace(",",""))
    rate = D(re.search(r"\$([\d.]+) / excess run", t).group(1))
    T[p.stem] = (allow, rate)
reg = {r['salesforce_account_id']: r['document_id'] for r in rd("contract_register.csv") if r['document_type']=='order_form'}
cust_by_stripe = {s['StripeCustomerId__c']: s for s in sf}
pa_by_sf = collections.defaultdict(list)
for m in pam:
    if m['salesforce_account_id']: pa_by_sf[m['salesforce_account_id']].append(m['product_account_id'])
seen = {}
for r in u: seen.setdefault(r['record_id'], r)
usage = collections.defaultdict(int)
for r in seen.values():
    if r['service_date'].startswith('2026-10'): usage[r['product_account_id']] += int(r['units'])
inv_by = {i['id']: i for i in inv}
billed = collections.defaultdict(dict)
for l in il:
    i = inv_by[l['invoice_id']]
    billed[i['customer_id']][(i['number'][3:9], i['number'][-1])] = (l['quantity'], l['unit_amount_decimal'], int(l['amount']), l['period_start'][:10], l['period_end'][:10], i['id'])
# GL October usage accrual per customer: 4010 in Oct 2026
glu = collections.defaultdict(D); glp = collections.defaultdict(D)
for g in gl:
    if g['Posting Period']=='Oct 2026' and g['Account Number']=='4010': glu[g['Customer Internal ID']] += D(g['Credit'])-D(g['Debit'])
    if g['Posting Period']=='Oct 2026' and g['Account Number']=='4000': glp[g['Customer Internal ID']] += D(g['Credit'])-D(g['Debit'])
print(f"{'customer':32} {'units':>7} {'allow':>6} {'rate':>5} {'exp$':>9} {'NovU$':>9} {'NovUqty':>7} {'GL4010':>9} {'GL4000':>9}")
for s in sf:
    sid = s['AccountId']; doc = reg[sid]; allow, rate = T[doc]
    pas = pa_by_sf.get(sid, [])
    units = sum(usage[p] for p in pas)
    if doc == 'OF-2026-157':
        allow = int(((D(30000)*15 + D(45000)*16)/D(31)).quantize(D(1), ROUND_HALF_UP))
    exp = (max(0, units-allow)*rate).quantize(D('0.01'), ROUND_HALF_UP)
    b = billed[s['StripeCustomerId__c']].get(('261101','U'))
    bamt = D(b[2])/100 if b else None
    print(f"{s['AccountName'][:32]:32} {units:7} {allow:6} {rate:5} {exp:9} {str(bamt):>9} {b[0] if b else '-':>7} {glu.get(s['NetSuiteCustomerInternalId__c'],D(0)):9} {glp.get(s['NetSuiteCustomerInternalId__c'],D(0)):9}  pas={len(pas)}")
print("unverified Oct units", usage['pa_676b6b455e0887'])
