#!/bin/sh
# One-command run of the full review (what the Claude Code skill calls).
#   ./run.sh [exports_dir] [reference_dir] [out_dir]      defaults: source reference outputs
# 1. verify the AI-read reference files against the source PDFs (quotes verbatim, values in quotes, coverage)
# 2. run the deterministic engine (same engine.js as the browser app) -> results.json + CSVs
# 3. recompute independently in Python and compare every customer number
set -u
cd "$(dirname "$0")"
EXP="${1:-source}"; REF="${2:-reference}"; OUT="${3:-outputs}"
mkdir -p "$OUT"
JSC=/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc
if command -v node >/dev/null 2>&1; then RUNJS="node app/cli.js"; elif [ -x "$JSC" ]; then RUNJS="$JSC app/engine.js app/cli.js --"; else echo "Needs node, or macOS (built-in jsc). Or open app/billing-review.html in a browser."; exit 2; fi

echo "1/3  Verifying reference files against the source PDFs"
python3 -I work/scripts/verify_reference.py work source/contract_register.csv "$REF/contract_terms.csv" "$REF/approvals.csv" "$OUT/reference_verification.csv" || { echo "STOP: a reference quote or value does not match its source."; exit 1; }

echo "2/3  Running the engine on $EXP"
$RUNJS "$EXP" "$REF" json > "$OUT/results.json" || exit 1
for f in summary.csv findings.csv proposed_october_jes.csv proposed_billing_corrections.csv four_way_match.csv checks.csv followups.csv; do
  $RUNJS "$EXP" "$REF" "csv:$f" > "$OUT/$f"
done
python3 -I -c "import json,sys; s=json.load(open(sys.argv[1]))['summary']; c=s['counts']; f=lambda v: f'\${v/100:,.2f}'
print(f\"     ready={s['ready']}  errors={c['Error']} open={c['Open']} explained={c['Explained']} follow-ups={c['Followup']}\")
print(f\"     underbilled {f(s['underbilled'])} | overbilled {f(s['overbilled'])} | Oct revenue 4010 {f(s['usageRevAdj'])} 4000 {f(s['platformRevAdj'])} | reclass {f(s['reclassAdj'])}\")" "$OUT/results.json"

echo "3/3  Independent recompute (Python Decimal; reads the CSVs and the contract text directly, not the engine or contract_terms.csv)"
python3 -I work/scripts/oracle_check.py "$EXP" work "$OUT/results.json" "$OUT/oracle_comparison.csv" "$REF/run_config.json" || { echo "STOP: engine and independent recompute differ."; exit 1; }
echo "Done. Results in $OUT/. Open app/billing-review.html to review them."
