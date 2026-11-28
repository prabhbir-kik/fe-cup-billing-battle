import csv, sys, collections
from decimal import Decimal as D
src = sys.argv[1]
def rd(f):
    with open(f"{src}/{f}", newline='', encoding='utf-8') as fh: return list(csv.DictReader(fh))
gl = rd("netsuite_gl_detail.csv")
print(collections.Counter((g['Transaction Type'], g['Posting Period'], g['Account Number'], g['Memo']) for g in gl).most_common())
print("created after cutoff", [(g['Internal ID'], g['Created At']) for g in gl if g['Created At'] > '2026-11-11T18:00'])
print("created range by type", {t: (min(g['Created At'] for g in gl if g['Transaction Type']==t), max(g['Created At'] for g in gl if g['Transaction Type']==t)) for t in {g['Transaction Type'] for g in gl}})
# balance per JE
bal = collections.defaultdict(D)
for g in gl: bal[g['Internal ID']] += D(g['Debit'])-D(g['Credit'])
print("unbalanced JEs", {k:v for k,v in bal.items() if v!=0})
for cid in ['335780','639373','437384','188999','810234','148565','839653','260381','186097','654552']:
    print("=== cust", cid)
    for g in gl:
        if g['Customer Internal ID']==cid: print("  ", g['Internal ID'], g['Line ID'], g['Transaction Type'], g['Document Number'], g['Date'], g['Posting Period'], g['Account Number'], g['Debit'], g['Credit'], g['Memo'], g['External Source ID'], g['Revenue Plan ID'], g['Created At'])
