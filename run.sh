#!/bin/sh
# One-command run of the full review (what the Claude Code skill calls).
#   sh run.sh [exports_dir] [reference_dir] [out_dir] [text_dir]      defaults: source reference outputs work
#   text_dir holds the text extracted from that month's PDFs (contracts and billing_followups). One folder per month,
#   for example: sh run.sh months/2026-11/exports months/2026-11/reference months/2026-11/outputs months/2026-11/text
# 1. verify the extracted reference files against the text of the source PDFs (quotes verbatim, values in quotes, coverage)
# 2. run the deterministic engine (same engine.js as the browser app) -> results.json + CSVs
# 3. recompute independently in Python and compare every customer number
# Exit codes: 0 = ready; 3 = ran to the end but NOT READY (outputs written, recompute run; numbers are provisional);
#             1 = a gate stopped the run (bad quote, or the recompute differs); 2 = no JavaScript runtime found.
set -u
cd "$(dirname "$0")"
EXP="${1:-source}"; REF="${2:-reference}"; OUT="${3:-outputs}"; TXT="${4:-work}"
mkdir -p "$OUT"
JSC=/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc
if command -v node >/dev/null 2>&1; then RUNJS="node app/cli.js"; elif [ -x "$JSC" ]; then RUNJS="$JSC app/engine.js app/cli.js --"; else echo "Needs node, or macOS (built-in jsc). Or open app/billing-review.html in a browser."; exit 2; fi

echo "1/3  Verifying reference files against the text extracted from the PDFs ($TXT)"
python3 -I work/scripts/verify_reference.py "$TXT" "$EXP/contract_register.csv" "$REF/contract_terms.csv" "$REF/approvals.csv" "$OUT/reference_verification.csv" || { echo "STOP: a reference quote or value does not match its source."; exit 1; }

echo "2/3  Running the engine on $EXP"
$RUNJS "$EXP" "$REF" json > "$OUT/results.json" || exit 1
rm -f "$OUT/proposed_october_jes.csv"   # renamed to proposed_jes.csv
for f in summary.csv findings.csv proposed_jes.csv proposed_billing_corrections.csv four_way_match.csv checks.csv followups.csv unverified_usage_scenarios.csv; do
  $RUNJS "$EXP" "$REF" "csv:$f" > "$OUT/$f"
done
python3 -I - "$OUT/results.json" "$REF" <<'PY'
import csv, json, pathlib, sys
r = json.load(open(sys.argv[1])); s = r["summary"]; c = s["counts"]; rv = s["review"]; ref = pathlib.Path(sys.argv[2])
usd = lambda v: f"${abs(v) / 100:,.2f}"
sgn = lambda v: ("+" if v >= 0 else "−") + usd(v)
fails = [x for x in r["checks"] if x["status"] == "FAIL"]; warns = [x for x in r["checks"] if x["status"] == "WARN"]
print("     Inputs OK" if s["ready"] else f"     NOT READY: {len(fails)} failing check{'s' if len(fails) != 1 else ''}. Fix them before using these numbers.")
for x in fails + warns:
    print(f"     {x['status']} {x['id']} {x['name']}: {x['detail']}")
print(f"     {c['Error']} findings need correction · {c['Open']} open · {c['Explained']} explained · {c['Followup']} follow-up{'s' if c['Followup'] != 1 else ''}")
print(f"     Underbilled {usd(s['underbilled'])} · overbilled {usd(s['overbilled'])} · {s['month']} revenue 4010 {sgn(s['usageRevAdj'])}, 4000 {sgn(s['platformRevAdj'])} · 1160 reclass {sgn(s['reclassAdj'])}")
so = r["signoff"]
print(f"     Sign-off: {so['reviewed']} of {len(so['required'])} reference lines that need sign-off (R1) · {rv['approved'] + rv['rejected'] + rv['needsInfo']} of {c['Error'] + c['Open']} Controller decisions (R2)")
sys.exit(0 if s["ready"] else 10)
PY
READY=$?

echo "3/3  Independent recompute (Python Decimal; reads the CSVs and the contract text directly, not the engine or contract_terms.csv)"
python3 -I work/scripts/oracle_check.py "$EXP" "$TXT" "$OUT/results.json" "$OUT/oracle_comparison.csv" "$REF/run_config.json" || { echo "STOP: engine and independent recompute differ."; exit 1; }
if [ "$READY" -ne 0 ]; then
  echo "Finished, NOT READY. Results in $OUT/ are provisional until the failing checks above are fixed."
  exit 3
fi
echo "Done. Results in $OUT/. Open app/billing-review.html to review them."
