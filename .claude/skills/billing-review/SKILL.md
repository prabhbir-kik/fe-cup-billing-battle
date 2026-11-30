---
name: billing-review
description: Run RelayCloud's month-end billing review. Claude reads any new contracts and messages and drafts the reference files with verbatim quotes. Deterministic gates verify those files, the engine runs the four-way match (contract, metering, Stripe, NetSuite), and an independent recompute checks the math. The result is a findings list, proposed October JEs and proposed billing corrections. Use when asked to "run the billing review", "do the October billing check", "check billing against contracts", or to rerun the review on a new month's export folder.
---

# Billing review: agent-run, gate-checked

Claude does the reading. Code does the math. A person approves.

Claude never produces a number that reaches a finding or a JE. Every number comes from `app/engine.js`, and the independent recompute (`work/scripts/oracle_check.py`) must agree with it.

The review has six steps (README, "The process in six steps"): 1 Load, 2 Read, 3 Run, 4 Sign off (R1), 5 Approve (R2), 6 Rerun and post. Claude does steps 1 to 3, then reports and answers questions. Steps 4 and 5 belong to people. In step 6 a person reruns `sh run.sh` and posts; this build posts nothing. Use these step and gate names when you report.

## Step 1 · Load: find the month's package
- October 2026 is the worked example: `source/`, `reference/`, text in `work/`, results in `outputs/`. Run it with `sh run.sh`. Never change those folders for another month.
- Any other month gets its own folder `months/<YYYY-MM>/` with `exports/` (the package), `reference/` (a copy of the previous month's reference folder, with `decisions.csv` reset to its header), `text/` and `outputs/`. Create what is missing; never edit an export file.
- Extract the text of every PDF in the package into `months/<YYYY-MM>/text/`: `.venv/bin/python -I work/scripts/pdftext.py months/<YYYY-MM>/exports/contracts months/<YYYY-MM>/text` and `.venv/bin/python -I work/scripts/pdftext.py months/<YYYY-MM>/exports months/<YYYY-MM>/text` (needs pypdf; see README, "Next month", for the one-time `.venv` setup).
- Read `START_HERE.pdf` for the period, the close cutoff and the stated row counts. Update that month's `reference/run_config.json` to match.

## Step 2 · Read the new contracts (AI-read; quotes must be verbatim)
October's are already read. Skip this step for October.
- For each `contract_register.csv` document that has no rows in that month's `reference/contract_terms.csv`, read its PDF in `contracts/`.
- Order forms follow one template, so a parser reads them: `python3 -I work/scripts/build_terms.py <text_dir> <exports_dir>/contract_register.csv <scratch>/terms_draft.csv`. Copy only the new documents' rows into the month's `contract_terms.csv`; never overwrite lines that are already there or signed off.
- For an amendment, add one row per term it changes. Copy the sentence from the PDF exactly into `source_quote`.
- An amendment changes only the terms it names; never copy unchanged terms onto it.
- Increments in the platform rate are rows of `platform_annual_fee_increment`. They are added to the base row, not substituted for it.

## Step 2 · Read the messages (AI-read)
October's are already read. Skip this step for October.
- Redraft that month's `reference/approvals.csv` from the new `billing_followups.pdf`: one row for each message that approves, requests, voids, holds or gives context. Copy the quote exactly.
- `controller_approved` is `Y` only when the Controller's own message approves the item.
- A request is never an approval.
- Never infer who owns a workspace from names or by elimination.

## Step 3 · Run
Run `sh run.sh` for October, or `sh run.sh months/<YYYY-MM>/exports months/<YYYY-MM>/reference months/<YYYY-MM>/outputs months/<YYYY-MM>/text` for any other month.
- Gate 1 · Contract check stops the run if any quote is not verbatim in its source, or any value is not in its quote.
- Gate 2 · Data check, then the four-way match: writes `outputs/results.json` and the CSVs. A failed data check marks the run NOT READY.
- Gate 3 · Math check stops the run if the independent recompute differs.
- Exit code 3 means the run finished but is NOT READY: report the failing checks it printed and **do not** present the findings as final. Every JE then says "Not ready: do not post" and no approval counts. Exit code 1 means Gate 1 or Gate 3 stopped the run.

## Report
- Lead with underbilled and overbilled (kept separate), the October revenue change by account, and the open items with conditional exposure (kept apart).
- Then list each error finding in priority order (the `priority` column: 1 recurs until a billing setup is fixed, 2 books wrong with the cause still to find, 3 billing fix only): customer, priority, period, amount, why the four sources disagree, the proposed billing document (November issue date) and the proposed October JE.
- Say plainly when a billing fix needs no October JE.
- End with the "Next:" line that `run.sh` printed (usually steps 4 and 5, which people do in the app).

## Answer questions
- Answer from the run's files: `outputs/findings.csv`, `proposed_jes.csv`, `proposed_billing_corrections.csv`, `four_way_match.csv`, `checks.csv`, `followups.csv` and `results.json`. Open a cited source row by its file and line (the line number is the CSV line, header = line 1).
- Trace a finding in this order: contract quote, metering, Stripe, NetSuite, then the fix. Cite each source as file:line.
- Quote numbers from the engine's results only. If a question needs a number the engine does not produce, say so. Do not compute it.
- For "what did the checks catch" on `break_test/`, run it into its own folder: `sh run.sh break_test reference outputs/break_test`.

## Optional: Slack approval loop for step 5
Only when the user asks, and only to a channel or DM the user names:
- Post `outputs/summary.csv` as a short digest, with one threaded reply per error or open finding.
- Name each finding by its stable key (`review.key`, e.g. `2026-10|437384|Usage|Error`) and its amounts, not only by F-xx: F numbers can change between runs. Read replies for approve or reject, but only from the approver the user names.
- Record each decision in `reference/decisions.csv` (the format the app's Controller decision fields write), with the replying approver's own initials. The engine then decides whether the approval counts.
- Never post without the user's explicit go-ahead. Never treat a reply from anyone other than the named approver as approval.

## Guardrails
- Claude never signs off a reference line (`reviewed_by`) and never records an approval on its own judgment. R1 belongs to the reviewer, R2 to the Controller, and the engine blocks an approval by the person who reviewed the lines behind it.
- Never edit files in the exports folder. Results cite file and CSV line, so the sources must stay as supplied.
- Never propose a correction that `outputs/findings.csv` shows as already applied (for example, an issued credit note that matches its approval).
- Usage with no verified owner gets no JE, no invoice and no credit. Show it as a range of conditional exposure. Never name a likely owner, rank customers as candidates, or reason by elimination; `unverified_usage_scenarios.csv` lists every customer the same way so that Billing can act once Product Operations verifies the owner.
