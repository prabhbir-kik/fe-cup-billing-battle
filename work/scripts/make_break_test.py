"""Build break_test/: a copy of the October exports with five known faults, to prove the checks fire.
Usage: python3 -I make_break_test.py <source_dir> <out_dir>
"""
import csv, io, sys, shutil, pathlib
src, out = map(pathlib.Path, sys.argv[1:3])
if out.exists(): shutil.rmtree(out)
out.mkdir()
for f in src.glob("*.csv"): shutil.copy(f, out / f.name)
def edit(name, fn):
    p = out / name; rows = list(csv.reader(open(p, encoding="utf-8"))); rows = fn(rows)
    with open(p, "w", newline="", encoding="utf-8") as fh: csv.writer(fh, lineterminator="\n").writerows(rows)
H = lambda rows, col: rows[0].index(col)
faults = []
# B1 drop one October usage record for Cedar Harbor Labs (pa_e6a75ee04d9e8b)
def b1(r):
    i = next(k for k, x in enumerate(r) if k and x[1] == "pa_e6a75ee04d9e8b" and x[3] == "2026-10-20"); faults.append(f"B1 product_usage.csv: deleted record {r[i][0]} (Cedar, 2026-10-20, {r[i][4]} runs)"); return r[:i] + r[i+1:]
edit("product_usage.csv", b1)
# B2 add a conflicting repeat: same record_id as a Kestrel record, different units
def b2(r):
    x = next(x for x in r[1:] if x[1] == "pa_b7b4fd74262254" and x[3] == "2026-10-05"); y = list(x); y[4] = str(int(x[4]) + 500)
    faults.append(f"B2 product_usage.csv: repeated record {x[0]} with {y[4]} runs instead of {x[4]}"); return r + [y]
edit("product_usage.csv", b2)
# B3 Stripe: Kestrel October usage billed at $0.05 instead of $0.06 (line and header changed consistently)
inv_id = {}
def b3(r):
    ui, ua, iv = H(r, "unit_amount_decimal"), H(r, "amount"), H(r, "invoice_id")
    for x in r[1:]:
        if x[iv] == "in_b7ca7f6e00b329":
            x[ui] = "5.00"; x[ua] = str(int(x[H(r, "quantity")]) * 5); inv_id["amt"] = x[ua]
            faults.append(f"B3 stripe_invoice_lines.csv: Kestrel Oct usage price 6.00 -> 5.00 cents/run (amount {x[ua]})")
    return r
edit("stripe_invoice_lines.csv", b3)
def b3h(r):
    for x in r[1:]:
        if x[0] == "in_b7ca7f6e00b329": x[H(r, "subtotal")] = x[H(r, "total")] = inv_id["amt"]
    return r
edit("stripe_invoices.csv", b3h)
# B4 mapping: Highwater Studio's product account loses its verified owner
def b4(r):
    for x in r[1:]:
        if x[0] == "pa_8106ec036dd8a2": x[1] = ""; faults.append("B4 product_account_mapping.csv: blanked salesforce_account_id for pa_8106ec036dd8a2 (Highwater Studio)")
    return r
edit("product_account_mapping.csv", b4)
# B5 GL: delete one posting line (breaks a journal and the row count)
def b5(r):
    i = next(k for k, x in enumerate(r) if k and x[0] == "JE-c0acb4eefbab5b" and x[1] == "2"); faults.append("B5 netsuite_gl_detail.csv: deleted line 2 of JE-c0acb4eefbab5b (Kestrel reclass)"); return r[:i] + r[i+1:]
edit("netsuite_gl_detail.csv", b5)
(out / "FAULTS.md").write_text("# Break test: injected faults\n\nThe October exports with five deliberate faults. A rerun must flag each one.\n\n" + "\n".join("- " + f for f in faults) + "\n")
print("\n".join(faults))
