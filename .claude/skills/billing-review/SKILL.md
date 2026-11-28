---
name: billing-review
description: Run RelayCloud's month-end billing review. Claude reads any new contracts and messages and drafts the reference files with verbatim quotes. Deterministic gates verify those files, the engine runs the four-way match (contract, metering, Stripe, NetSuite), and an independent recompute checks the math. The result is a findings list, proposed October JEs and proposed billing corrections. Use when asked to "run the billing review", "do the October billing check", "check billing against contracts", or to rerun the review on a new month's export folder.
---

# Billing review: agent-run, gate-checked

Claude does the reading. Code does the math. A person approves.

Claude never produces a number that reaches a finding or a JE. Every number comes from `app/engine.js`, and the independent recompute (`work/scripts/oracle_check.py`) must agree with it.

## Steps

1. **Find the month's package.**
   - Put the exports in a folder; `source/` is the October 2026 example.
   - Read `START_HERE.pdf` for the period, the close cutoff and the stated row counts.
   - Update `reference/run_config.json` to match. Do not edit any export file.

2. **Intake new contracts (AI-read; quotes must be verbatim).**
   - For each `contract_register.csv` document that has no rows in `reference/contract_terms.csv`, read its PDF in `contracts/`.
   - Order forms follow one template. Run `python3 -I work/scripts/build_terms.py` to parse them.
   - For an amendment, add one row per term it changes. Copy the sentence from the PDF exactly into `source_quote`.
   - An amendment changes only the terms it names; never copy unchanged terms onto it.
   - Increments in the platform rate are rows of `platform_annual_fee_increment`. They are added to the base row, not substituted for it.
   - First extract the PDF text into `work/contract_text/` with `work/scripts/pdftext.py` (needs pypdf; see README section 5 for the one-time `.venv` setup).

3. **Intake messages (AI-read).**
   - Add a row to `reference/approvals.csv` for each message that approves, requests, voids, holds or gives context. Copy the quote exactly.
   - `controller_approved` is `Y` only when the Controller's own message approves the item.
   - A request is never an approval.
   - Never infer who owns a workspace from names or by elimination.

4. **Run the gates and the engine:** `./run.sh <exports_dir> reference outputs`.
   - Step 1 stops if any quote is not verbatim in its source, or any value is not in its quote.
   - Step 2 writes `outputs/results.json` and the CSVs.
   - Step 3 stops if the independent recompute differs.
   - Exit code 3 means the run finished but is NOT READY: report the failing checks it printed and **do not** present the findings as final. Exit code 1 means a gate stopped the run.

5. **Report.**
   - Lead with underbilled and overbilled (kept separate), the October revenue change by account, and the open items with conditional exposure (kept apart).
   - Then list each error finding in priority order (the `priority` column: 1 recurs until a billing setup is fixed, 2 one-off with the books wrong, 3 one-off billing fix): customer, priority, period, amount, why the four sources disagree, the proposed billing document (November issue date) and the proposed October JE.
   - Say plainly when a billing fix needs no October JE.

6. **Answer questions.**
   - Answer from the run's files: `outputs/findings.csv`, `proposed_jes.csv`, `proposed_billing_corrections.csv`, `four_way_match.csv`, `checks.csv`, `followups.csv` and `results.json`. Open a cited source row by its file and line (the line number is the CSV line, header = line 1).
   - Trace a finding in this order: contract quote, metering, Stripe, NetSuite, then the fix. Cite each source as file:line.
   - Quote numbers from the engine's results only. If a question needs a number the engine does not produce, say so. Do not compute it.
   - For "what did the checks catch" on `break_test/`, run it into its own folder: `sh run.sh break_test reference outputs/break_test`.

7. **Approval loop (optional: Slack).** Only when the user asks, and only to a channel or DM the user names:
   - Post `outputs/summary.csv` as a short digest, with one threaded reply per error or open finding.
   - Name each finding by its stable key (`review.key`, e.g. `2026-10|437384|Usage|Error`) and its amounts, not only by F-xx: F numbers can change between runs. Read replies for approve or reject, but only from the approver the user names.
   - Record each decision in `reference/decisions.csv` (the format the app's Controller decision fields write), with the replying approver's own initials. The engine then decides whether the approval counts.
   - Never post without the user's explicit go-ahead. Never treat a reply from anyone other than the named approver as approval.

## Guardrails
- Claude never signs off a reference line (`reviewed_by`) and never records an approval on its own judgment. R1 belongs to the reviewer, R2 to the Controller, and the engine blocks an approval by the person who reviewed the lines behind it.
- Never edit files in the exports folder. Results cite file and CSV line, so the sources must stay as supplied.
- Never propose a correction that `outputs/findings.csv` shows as already applied (for example, an issued credit note that matches its approval).
- Usage with no verified owner gets no JE, no invoice and no credit. Show it as a range of conditional exposure.
