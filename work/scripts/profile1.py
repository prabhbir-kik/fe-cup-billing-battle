import csv, sys, collections
from decimal import Decimal as D
src = sys.argv[1]
def rd(f): 
    with open(f"{src}/{f}", newline='', encoding='utf-8') as fh: return list(csv.DictReader(fh))
u = rd("product_usage.csv"); bc = rd("usage_batch_controls.csv")
print("usage rows", len(u), "unique record_id", len({r['record_id'] for r in u}))
c = collections.Counter(r['record_id'] for r in u)
dups = [k for k,v in c.items() if v>1]
for k in dups:
    for r in u:
        if r['record_id']==k: print("  DUP", r)
print("status", collections.Counter(r['record_status'] for r in u))
print("sku", collections.Counter(r['sku'] for r in u))
rep = [r for r in u if r['replaces_record_id']]
print("replaces rows", len(rep))
for r in rep: print("  REP", r)
print("ingested after cutoff", [r for r in u if r['ingested_at'] > '2026-11-11T18:00'] [:5])
late = [r for r in u if r['ingested_at'][:10] > r['service_date'] and (D(r['ingested_at'][8:10]) - D(r['service_date'][8:10]) > 1 if r['ingested_at'][:7]==r['service_date'][:7] else True)]
print("late ingest (>1 day) count", len(late))
for r in late[:15]: print("  LATE", r['record_id'], r['product_account_id'], r['service_date'], r['ingested_at'], r['units'], r['record_status'])
# blanks / zeros
print("blank units", sum(1 for r in u if r['units']==''), "zero units", sum(1 for r in u if r['units']=='0'))
print("dates", min(r['service_date'] for r in u), max(r['service_date'] for r in u), len({r['service_date'] for r in u}))
print("batch mismatch to service date", sum(1 for r in u if r['batch_id'] != 'batch-'+r['service_date']))
# dedupe by record_id (keep first), compare to controls
seen = {}
for r in u: seen.setdefault(r['record_id'], r)
dd = list(seen.values())
by = collections.defaultdict(lambda: [0,0])
for r in dd:
    if r['record_status']=='active':
        by[r['service_date']][0]+=1; by[r['service_date']][1]+=int(r['units'] or 0)
bad = 0
for b in bc:
    a = by[b['service_date']]
    if a[0]!=int(b['distinct_active_record_count']) or a[1]!=int(b['active_units_total']):
        bad += 1; print("  CTRL DIFF", b['service_date'], "file", a, "ctrl", b['distinct_active_record_count'], b['active_units_total'])
print("control days with diff:", bad, "of", len(bc))
print("pa per day counts", collections.Counter(len([1 for r in dd if r['service_date']==d]) for d in {r['service_date'] for r in dd}))
