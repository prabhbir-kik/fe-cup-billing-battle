#!/bin/sh
# Assemble outputs/site/: the app plus a bundled copy of the October package (for a hosted demo).
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SITE="$ROOT/outputs/site"
rm -rf "$SITE"; mkdir -p "$SITE/data"
cp "$ROOT/app/billing-review.html" "$SITE/index.html"
cp "$ROOT/app/engine.js" "$SITE/engine.js"
cp "$ROOT"/source/*.csv "$SITE/data/"
cp "$ROOT/reference/contract_terms.csv" "$ROOT/reference/approvals.csv" "$ROOT/reference/decisions.csv" "$ROOT/reference/run_config.json" "$SITE/data/"
echo "site built at $SITE"
