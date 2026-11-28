import csv, sys, collections
from decimal import Decimal as D
src = sys.argv[1]
def rd(f):
    with open(f"{src}/{f}", newline='', encoding='utf-8') as fh: return list(csv.DictReader(fh))
sf = rd("salesforce_accounts.csv"); inv = rd("stripe_invoices.csv"); il = rd("stripe_invoice_lines.csv")
ob = rd("netsuite_opening_balances.csv"); rp = rd("netsuite_revenue_plan_detail.csv"); gl = rd("netsuite_gl_detail.csv")
L = {l['invoice_id']: l for l in il}
byc = collections.defaultdict(list)
for i in inv: byc[i['customer_id']].append(i)
obal = collections.defaultdict(dict)
for o in ob: obal[o['Customer Internal ID']][o['Account Number']] = D(o['Debit Balance'])-D(o['Credit Balance'])
print("opening refs", collections.Counter(o['Source Reference'][:9] for o in ob), collections.Counter(o['As Of Date'] for o in ob))
for s in sf:
    c = s['StripeCustomerId__c']; n = s['NetSuiteCustomerInternalId__c']
    rows = sorted(byc[c], key=lambda i: i['number'])
    desc = "; ".join(f"{i['number'][3:]}={int(i['total'])/100:.2f}@{L[i['id']]['unit_amount_decimal']}[{L[i['id']]['price_id'][-4:]}]({L[i['id']]['period_start'][:10]}→{L[i['id']]['period_end'][:10]}){i['status'][0]}" for i in rows)
    print(f"{s['AccountName'][:22]:22} {n} OB 1100={obal[n]['1100']} 1150={obal[n]['1150']} 1160={obal[n]['1160']} 2200={obal[n]['2200']}")
    print("     ", desc)
# revenue plan summary
print("plan types", collections.Counter(r['Plan Type'] for r in rp))
print("plan rows per cust", collections.Counter(collections.Counter(r['Customer Internal ID'] for r in rp).values()))
print("plans per cust", collections.Counter(len({r['Revenue Plan ID'] for r in rp if r['Customer Internal ID']==c}) for c in {r['Customer Internal ID'] for r in rp}))
print("source docs", collections.Counter(r['Source Document ID'][:5] for r in rp))
gl_ids = {g['Internal ID'] for g in gl}
octr = [r for r in rp if r['Posting Period']=='Oct 2026']
print("Oct plan rows", len(octr), "journal not in GL", [(r['Customer Internal ID'], r['Journal Internal ID']) for r in octr if r['Journal Internal ID'] not in gl_ids])
glrev = {g['Internal ID']: D(g['Credit']) for g in gl if g['Account Number']=='4000'}
print("Oct plan vs GL amt diff", [(r['Customer Internal ID'], r['Recognized Amount'], glrev.get(r['Journal Internal ID'])) for r in octr if D(r['Recognized Amount'])!=glrev.get(r['Journal Internal ID'])])
print("planned!=recognized Oct", [(r['Customer Internal ID'], r['Planned Amount'], r['Recognized Amount']) for r in octr if r['Planned Amount']!=r['Recognized Amount']])
print("plan updated at", collections.Counter(r['Plan Updated At'] for r in rp))
# sum of planned per plan
tot = collections.defaultdict(D)
for r in rp: tot[(r['Customer Internal ID'], r['Revenue Plan ID'], r['Source Document ID'])] += D(r['Planned Amount'])
for k, v in sorted(tot.items()): print("  plan", k, v, min(r['Recognition Start'] for r in rp if r['Revenue Plan ID']==k[1]), max(r['Recognition End Exclusive'] for r in rp if r['Revenue Plan ID']==k[1]), sum(1 for r in rp if r['Revenue Plan ID']==k[1]))
