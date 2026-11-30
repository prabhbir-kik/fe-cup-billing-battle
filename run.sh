#!/bin/sh
# Step 3 of the review (README, "The process in six steps"). The Claude Code skill calls this too.
#   sh run.sh [exports_dir] [reference_dir] [out_dir] [text_dir]      defaults: source reference outputs work
#   text_dir holds the text extracted from that month's PDFs (contracts and billing_followups). One folder per month,
#   for example: sh run.sh months/2026-11/exports months/2026-11/reference months/2026-11/outputs months/2026-11/text
# Gate 1 · Contract check  every extracted value is in its verbatim quote, and every quote is in its PDF's text. Fails: stop.
# Gate 2 · Data check      the engine's completeness and ledger checks, then the four-way match -> results.json + CSVs.
#                          Fails: the run finishes but is NOT READY.
# Gate 3 · Math check      a separate Python program recomputes 240 key numbers. Differs: stop.
# Exit codes: 0 = ready; 3 = finished but NOT READY (numbers are provisional); 1 = Gate 1 or Gate 3 stopped the run;
#             2 = no JavaScript runtime found.
set -u
cd "$(dirname "$0")"
EXP="${1:-source}"; REF="${2:-reference}"; OUT="${3:-outputs}"; TXT="${4:-work}"
mkdir -p "$OUT"
JSC=/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc
if command -v node >/dev/null 2>&1; then RUNJS="node app/cli.js"; elif [ -x "$JSC" ]; then RUNJS="$JSC app/engine.js app/cli.js --"; else echo "Needs node, or macOS (built-in jsc). Or open app/billing-review.html in a browser."; exit 2; fi

echo "Gate 1 · Contract check: every extracted term and message against the text of its PDF ($TXT/)"
python3 -I work/scripts/verify_reference.py "$TXT" "$EXP/contract_register.csv" "$REF/contract_terms.csv" "$REF/approvals.csv" "$OUT/reference_verification.csv" || { echo "STOP at Gate 1: a quote or value does not match its PDF. Fix the line in $REF/ and rerun."; exit 1; }

# October only: copy source/ and reference/ into app/october-package.js, so the review page loads them with one click.
if [ "$EXP" = source ] && [ "$REF" = reference ]; then
  python3 -I work/scripts/build_app_package.py source reference app/october-package.js >/dev/null || echo "     Note: app/october-package.js was not rebuilt. In the review page, choose the two folders instead."
fi

echo "Gate 2 · Data check, then the four-way match ($EXP/)"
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
done = so["todo"] == 0 and not any(rv[k] for k in ("pending", "blocked", "stale", "needsInfo"))
sys.exit(10 if not s["ready"] else 11 if done else 0)
PY
STATE=$?

echo "Gate 3 · Math check: a separate Python program recomputes, from the exports and the PDF text (not the engine or contract_terms.csv)"
python3 -I work/scripts/oracle_check.py "$EXP" "$TXT" "$OUT/results.json" "$OUT/oracle_comparison.csv" "$REF/run_config.json" || { echo "STOP at Gate 3: the engine and the recompute differ. See $OUT/oracle_comparison.csv."; exit 1; }
case "$STATE" in
  0)  echo "Done. Ready: all three gates passed. Results in $OUT/."
      echo "Next: step 4, the reviewer signs off the lines, and step 5, the Controller decides each finding."
      echo "      Both are in app/billing-review.html. Then rerun (step 6)." ;;
  11) echo "Done. Ready: all three gates passed, and every line and finding is decided. Results in $OUT/."
      echo "Next: step 6. Book the JEs marked \"Approved by\" in proposed_jes.csv and issue the approved"
      echo "      documents in proposed_billing_corrections.csv. This build posts nothing." ;;
  *)  echo "Finished, NOT READY. Results in $OUT/ are provisional."
      echo "Next: fix the failing checks above, then rerun. No approval counts until the run is ready."
      exit 3 ;;
esac
