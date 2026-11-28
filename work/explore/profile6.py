import csv, sys, collections, re, pathlib
from decimal import Decimal as D, ROUND_HALF_UP
src = sys.argv[1]
def rd(f):
    with open(f"{src}/{f}", newline='', encoding='utf-8') as fh: return list(csv.DictReader(fh))
sf = rd("salesforce_accounts.csv"); pam = rd("product_account_mapping.csv"); u = rd("product_usage.csv")
inv = rd("stripe_invoices.csv"); il = rd("stripe_invoice_lines.csv"); ob = rd("netsuite_opening_balances.csv")
T = {}
for p in pathlib.Path(sys.argv[2]).glob("OF-*.txt"):
    t = p.read_text()
    T[p.stem] = (int(re.search(r"([\d,]+) included runs", t).group(1).replace(",","")), D(re.search(r"\$([\d.]+) / excess run", t).group(1)))
reg = {r['salesforce_account_id']: r for r in rd("contract_register.csv") if r['document_type']=='order_form'}
pa = collections.defaultdict(list)
for m in pam:
    if m['salesforce_account_id']: pa[m['salesforce_account_id']].append(m['product_account_id'])
seen = {}
for r in u: seen.setdefault(r['record_id'], r)
sep = collections.defaultdict(int)
for r in seen.values():
    if r['service_date'].startswith('2026-09'): sep[r['product_account_id']] += int(r['units'])
L = {l['invoice_id']: l for l in il}
ui = {(i['customer_id'], i['number'][3:9]): i for i in inv if i['number'].endswith('-U')}
o1150 = {o['Customer Internal ID']: D(o['Debit Balance'])-D(o['Credit Balance']) for o in ob if o['Account Number']=='1150'}
for s in sf:
    r = reg[s['AccountId']]; allow, rate = T[r['document_id']]
    start = int(r['effective_from'][8:10])
    days = 30 - start + 1
    a = int((D(allow)*days/30).quantize(D(1), ROUND_HALF_UP)) if start>1 else allow
    units = sum(sep[p] for p in pa[s['AccountId']])
    exp = (max(0, units-a)*rate).quantize(D('0.01'), ROUND_HALF_UP)
    i = ui.get((s['StripeCustomerId__c'], '261001'))
    b = D(i['total'])/100 if i else D(0)
    flag = "" if exp==b==o1150[s['NetSuiteCustomerInternalId__c']] else "  <<<"
    print(f"{s['AccountName'][:24]:24} sepunits={units:6} allow={a:6} exp={exp:9} billed={b:9} OB1150={o1150[s['NetSuiteCustomerInternalId__c']]:9}{flag}")
print("unverified Sep units", sep['pa_676b6b455e0887'])
