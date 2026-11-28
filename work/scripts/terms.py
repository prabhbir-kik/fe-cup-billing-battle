import sys, re, pathlib, collections
d = pathlib.Path(sys.argv[1])
texts = {p.stem: p.read_text() for p in sorted(d.glob("OF-*.txt"))}
# count line frequency to find non-boilerplate lines
freq = collections.Counter(l.strip() for t in texts.values() for l in set(t.splitlines()))
for k, t in texts.items():
    lines = t.splitlines()
    cust = lines[lines.index(next(l for l in lines if l.startswith("CUSTOMER / BILL TO")))+1].replace(" RelayCloud, Inc.","")
    term = next(l for l in lines if re.match(r"^\w+ \d+, 2026 ", l))
    fee = next(l for l in lines if "in advance $" in l)
    allow = next(l for l in lines if "included runs" in l)
    rate = next(l for l in lines if "excess run" in l)
    print(f"{k} | {cust} | {term} | {fee} | {allow} | {rate}")
    uniq = [l for l in lines if freq[l.strip()] <= 3 and not any(s in l for s in ["CUSTOMER","Suite","Denver, CO","Billing contact","@","/s/","|","Date signed",cust.split(',')[0],"included runs","excess run","in advance $","COMMITMENT"]) and not re.match(r"^\w+ \d+, 2026 ", l)]
    for u in uniq: print("     >>", u)
