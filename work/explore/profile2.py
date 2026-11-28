import csv, sys, collections
from datetime import datetime, date
src = sys.argv[1]
def rd(f):
    with open(f"{src}/{f}", newline='', encoding='utf-8') as fh: return list(csv.DictReader(fh))
u = rd("product_usage.csv")
lag = collections.Counter()
for r in u:
    ing = datetime.fromisoformat(r['ingested_at']); sd = date.fromisoformat(r['service_date'])
    d = (ing.date() - sd).days
    lag[d]+=1
    if d>1: print("LAG", d, r)
print(lag)
print("zero rows:", [(r['product_account_id'], r['service_date']) for r in u if r['units']=='0'])
inv = rd("stripe_invoices.csv"); il = rd("stripe_invoice_lines.csv")
print(collections.Counter((r['number'][3:9], r['number'][-1], r['status']) for r in inv))
print("source_system", collections.Counter(r['source_system'] for r in inv))
print("discounts", [r for r in inv if r['total_discount_amount']!='0'])
print("subtotal!=total", [r['id'] for r in inv if r['subtotal']!=r['total']])
print("line discounts", [r for r in il if r['discount_amount']!='0'])
print("proration", [r for r in il if r['proration']!='false'])
# invoice total vs lines
tot = collections.defaultdict(int)
for l in il: tot[l['invoice_id']] += int(l['amount'])
print("hdr vs lines diff", [(i['id'], i['subtotal'], tot[i['id']]) for i in inv if int(i['subtotal'])!=tot[i['id']]])
print("invoices w/o lines", [i['id'] for i in inv if i['id'] not in tot])
print("lines per invoice", collections.Counter(collections.Counter(l['invoice_id'] for l in il).values()))
print("products", collections.Counter(l['product_id'] for l in il))
# non-standard numbers
print("odd numbers", [i['number'] for i in inv if not i['number'].startswith('RC-')])
print("created>cutoff", [i['number'] for i in inv if i['created'] > '2026-11-11T18'])
