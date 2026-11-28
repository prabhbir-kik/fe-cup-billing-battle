# RelayCloud Billing Review — Finance Engineer Cup II, Round 1

A reusable month-end review that checks each customer four ways — **contract ↔ metering ↔ Stripe ↔ NetSuite** — and turns every disagreement into a finding with evidence, a billing correction (November issue date) and, only where the October books are wrong, a proposed October JE.

## Run it (pick one)

| Way | Steps | Needs |
|---|---|---|
| **Browser** | Open `app/billing-review.html`. Choose `source/` as the exports folder and `reference/` as the reference folder. | Any modern browser. Nothing is uploaded. |
| **One command** | `./run.sh` (or `./run.sh <exports_dir> reference <out_dir>` for another month) | macOS, or any machine with `node`; plus `python3` (standard library only) for the verification steps |
| **Claude Code** | Open Claude Code in this folder and ask *"run the billing review"*. The `billing-review` skill reads new contracts and messages, then calls `run.sh`. | Claude Code |

A new month needs no code change: drop the new exports in a folder, add term lines for any new contract documents (Claude drafts them with verbatim quotes; the verifier checks them), update the period and cutoff in `reference/run_config.json`, and rerun. To extract text from new contract PDFs, run `pip install -r work/requirements.txt` once, then `python3 -I work/scripts/pdftext.py <contracts_dir> work/contract_text`. The October text is already extracted, so the October run needs no install.

## October 2026 results

| | |
|---|---|
| Underbilled (October service) | **$6,835.53** — Juniper Signal Works $3,135.22, Yarrow Ridge $3,074.28, Meridian $526.03, Beacon Marsh $100.00 |
| Overbilled (October service) | **$3,096.80** — Cedar Harbor Labs |
| October revenue change | **+$3,638.73** — 4010 +$3,112.70, 4000 +$526.03; plus incremental 1160 reclass $526.03 |
| Conditional exposure (not booked) | $0.00 – $19,904.80 — 49,762 runs on an unverified workspace |
| Bridges | GL 4010 $74,831.90 → $77,944.60 expected; GL 4000 $93,764.36 → $94,290.39 expected |

Full detail: `outputs/findings.csv`, `outputs/proposed_october_jes.csv`, `outputs/proposed_billing_corrections.csv`, `outputs/four_way_match.csv`, `outputs/checks.csv`, `outputs/followups.csv`.

### Findings
| ID | Customer | What the four sources show | Billing (Nov issue date) | October JE |
|---|---|---|---|---|
| F-01 | Juniper Signal Works | Billed $0.05/run; contract $0.16. Same price ID billed $0.16 in September; no document changed the rate. | Supplemental invoice $3,135.22 | Dr 1150 / Cr 4010 $3,135.22 |
| F-02 | Cedar Harbor Labs | Amendment AM-OF-2026-157 (allowance 30,000→45,000 from Oct 16) never loaded to billing. Day-weighted allowance 37,742; billing used 30,000. | Credit note $3,096.80 | Dr 4010 / Cr 1150 $3,096.80 |
| F-03 | Yarrow Ridge | 25,619 runs over allowance; no usage invoice and no accrual. | Usage invoice $3,074.28 | Dr 1150 / Cr 4010 $3,074.28 |
| F-04 | Meridian Process Systems | Amendment AM-OF-2026-164 ($48K→$60K from Oct 16) never loaded. Catch-up $526.03 not billed; increment not recognised. | Supplemental invoice $526.03 | Dr 2200 / Cr 4000 $526.03; Dr 1160 / Cr 2200 $526.03 |
| F-05 | Beacon Marsh | 1,000 runs for Oct 31 ingested Nov 3, after the Nov 1 invoice. The Nov 5 accrual already includes them. | Supplemental invoice $100.00 | **None** — books already right; the $100 left in 1150 clears when the invoice posts |
| F-06 | Workspace pa_676b6b455e0887 | 49,762 runs, no verified owner (MSG-2026-131). Not mapped to any customer — including Willow Passage. | None | None — Product Operations to verify ownership |
| F-07–F-13 | Explained | Void Alder credit; Zephyr's approved $100 concession applied once; Westhaven duplicate row excluded; Aspen Vale under allowance; Silver Current and Timberline aggregated correctly; Willow's $250 request not approved. | None | None |

Follow-ups (later service): Meridian's Nov 1 platform invoice is $4,000 vs $5,000; load both amendments and fix the Juniper Signal Works price before the Dec 1 run; add an increment element to Meridian's revenue plan (base unchanged).

## How you know the numbers are right

1. **AI reads; code checks what it read.** Claude drafts `reference/contract_terms.csv` (125 term lines) and `reference/approvals.csv` (10 messages) with page and quote. `work/scripts/verify_reference.py` confirms every quote is verbatim in its PDF and every value appears in its quote — 167 checks, 0 failures. (It caught a real slip: a quote that joined a word the PDF hyphenates across a line.)
2. **Independent witnesses, not one.** A wrong extracted term cannot hide: the price test compares contract to Stripe, and test T04 compares this month's price to last month's with no reference to the extracted terms at all.
3. **The math is computed twice.** `app/engine.js` (JavaScript, integer cents) and `work/scripts/oracle_check.py` (Python `Decimal`, no shared code) agree on **240 of 240** numbers. The recompute reads the source CSVs and the contract text extracted from the PDFs (`work/contract_text/`). It does not read the engine or `contract_terms.csv`. It takes the period and cutoff from `run_config.json`, so it runs on every package, not only October. For a customer with no verified product account, it checks that usage is "Not measurable" rather than comparing zeros.
4. **Gates before findings.** 44 checks run first: file headers and row counts against START_HERE, usage de-duplication, usage vs independent batch controls on all 61 days, GL balance, opening-balance shape, plan-to-GL join, prior-month accrual release. Any failure marks the run *Not ready*.
5. **The checks are proven to fire.** `break_test/` is the same package with five injected faults (`break_test/FAULTS.md`). `./run.sh break_test reference outputs/break_test` flags each one and marks the run *Not ready*. The independent recompute still agrees with the engine on the faulty data (240 of 240), which shows it is not tuned to October's answers.

6. **People review; code enforces the review.** See *Human review* below. `python3 -I work/scripts/review_gate_test.py` proves each review gate blocks what it should (7 tests, on temporary copies with test initials).

## Human review (R1, R2)
Claude drafts the reference lines and the engine proposes every correction, but nothing counts as approved until people sign it off. The code does not do the review; it enforces it.

| Step | Who | Where | What the code enforces |
|---|---|---|---|
| **R1 · Reference sign-off** (before approval) | Revenue accountant | App → **Review terms** tab: enter your initials, tick each line after checking it against the PDF (the source links open the page). Download `contract_terms.csv` / `approvals.csv` into `reference/`. | A finding that relies on an unreviewed line is **Provisional** and cannot be approved. The run still works; check C11 shows what is left. |
| **R2 · Controller decision** (after the run) | Controller | App → each finding → **Human review**: decision, initials, note. Download `decisions.csv` into `reference/`. | A JE or billing document shows **Approved** only if (1) the lines behind it are reviewed, (2) the approver did not review them, and (3) the amounts are the ones approved. Otherwise it is **Blocked** or **Stale** (checks C19–C21). |

Review edits stay in your browser until you download the files; the app shows a banner until then. `run.sh` reads `reference/decisions.csv`, so the CSVs in `outputs/` carry the same review status. The submitted files hold no sign-offs or approvals: those belong to the people doing the review.

## Policy choices (from START_HERE)
- Platform revenue = actual service days ÷ 365 per component (base kept, increment added), each rounded once; billing periods covering October are reconciled separately from revenue.
- Usage: verified accounts aggregated before one calendar-month allowance; partial months and amendments weighted by days, rounded once; charge rounded once.
- Contract asset: reverse the prior reclass, recompute 2200 per customer, propose only the increment; never net customers or usage against platform.
- Credits: issued notes only; a November credit reduces AR and 1150, never revenue a second time. Requests are not approvals.
- Proposed billing documents use November issue dates; October-service corrections post to Oct 2026. Nothing is posted or issued.

## Folder
- `source/` — contestant package, untouched. `reference/` — reviewed inputs the team maintains: contract terms, message approvals, Controller decisions (`decisions.csv`) and `run_config.json`. `app/` — the engine and the browser app. `work/` — build and verification scripts, extracted PDF text. `outputs/` — results. `break_test/` — injected-fault copy. `.claude/skills/billing-review/` — the agent runbook.
