"""Gate 1 must stop a misread value, not only a misquoted sentence.

Each case copies the reference files to a temporary folder, changes one extracted value the way a
misread would (a dropped digit, a moved decimal point, the old value of a change), and runs
verify_reference.py on the copy. Every case must fail Gate 1. The real reference files are not touched.
Usage: python3 -I work/scripts/gate1_misread_test.py
"""
import csv, io, pathlib, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[2]
REF = ROOT / "reference"
CASES = [  # (description, file, key column, key value prefix, term, misread value[, current value when the key is not unique])
    ("Juniper overage rate $0.16 read as 0.05", "contract_terms.csv", "document_id", "OF-2026-331", "overage_rate", "0.05"),
    ("Cedar Harbor overage rate $0.40 read as 0.04", "contract_terms.csv", "document_id", "OF-2026-157", "overage_rate", "0.04"),
    ("Cedar Harbor amended allowance: the old value 30,000 instead of 45,000", "contract_terms.csv", "document_id", "AM-OF-2026-157", "usage_allowance", "30000"),
    ("Juniper allowance 30,000 read as 3,000", "contract_terms.csv", "document_id", "OF-2026-331", "usage_allowance", "3000"),
    ("Meridian catch-up $526.03 read as 526.00", "contract_terms.csv", "document_id", "AM-OF-2026-164", "platform_one_time_charge", "526.00", "526.03"),
    ("Zephyr concession $100.00 read as 10.00", "approvals.csv", "message_id", "MSG-2026-108", None, "10.00"),
]

def run_gate(terms, approvals, out):
    return subprocess.run([sys.executable, "-I", str(ROOT / "work/scripts/verify_reference.py"), str(ROOT / "work"), str(ROOT / "source/contract_register.csv"),
                           str(terms), str(approvals), str(out)], capture_output=True, text=True)

def main():
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        base = run_gate(REF / "contract_terms.csv", REF / "approvals.csv", tmp / "rv.csv")
        print(("PASS  " if base.returncode == 0 else "FAIL  ") + "unchanged reference files pass Gate 1: " + base.stdout.splitlines()[0]); bad += base.returncode != 0
        for desc, fname, keycol, key, term, value, *old in CASES:
            rows = list(csv.DictReader(io.StringIO((REF / fname).read_text(encoding="utf-8")))); hdr = list(rows[0].keys())
            hit = [r for r in rows if r[keycol].startswith(key) and (term is None or r["term"] == term)]
            field = "amount_usd" if fname == "approvals.csv" else "value"
            if old: hit = [r for r in hit if r[field] == old[0]]
            if len(hit) != 1:
                print(f"FAIL  {desc}: expected one row to change, found {len(hit)}"); bad += 1; continue
            hit[0][field] = value
            copy = tmp / fname
            with open(copy, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, hdr); w.writeheader(); w.writerows(rows)
            terms = copy if fname == "contract_terms.csv" else REF / "contract_terms.csv"
            appr = copy if fname == "approvals.csv" else REF / "approvals.csv"
            p = run_gate(terms, appr, tmp / "rv.csv")
            caught = p.returncode != 0
            print(("PASS  " if caught else "FAIL  ") + f"{desc}: Gate 1 {'stops the run' if caught else 'did NOT stop the run'}"); bad += not caught
            copy.unlink()
    total = len(CASES) + 1
    print(f"{total - bad} of {total} Gate 1 misread tests pass")
    sys.exit(1 if bad else 0)

main()
