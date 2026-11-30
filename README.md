# RelayCloud Billing Review — Finance Engineer Cup II, Round 1

For each customer, this review checks that four sources agree: **contract ↔ metering ↔ Stripe ↔ NetSuite**. Each disagreement becomes a finding. A finding comes with its evidence, a proposed billing fix (November issue date) and, where October's books are wrong, a proposed October JE. Nothing is posted or issued.

**A parser and Claude read the documents. Code does every calculation. People approve.**

## The process in six steps

| Step | Who | What happens | Where |
|---|---|---|---|
| **1 · Load** | Reviewer | Put the month's package in its own folder and never edit it. The package has 12 CSV exports (Salesforce, metering, Stripe, NetSuite), the contract PDFs and the billing follow-up messages. | October: `source/` |
| **2 · Read** | Parser and Claude | A parser reads the 30 standard order forms. Claude reads the 2 amendments and the messages. Each value is stored next to the exact sentence it came from. This is the only AI step. | `reference/contract_terms.csv`, `reference/approvals.csv` |
| **3 · Run** | Code | `sh run.sh` runs three gates and the four-way match (see the next table). It takes a few seconds. | Results in `outputs/` |
| **4 · Sign off (R1)** | Reviewer | Check the 31 lines that need sign-off against their PDFs. | App, Review terms tab |
| **5 · Approve (R2)** | Controller, not the reviewer | Approve or reject each finding, or ask for more information. | App, Findings tab |
| **6 · Rerun and post** | Reviewer | Run `sh run.sh` again. Book each JE marked "Approved by". Issue each approved billing document. | Outside this build |

For October, steps 1 and 2 are done. A judge starts at step 3. The last line of `sh run.sh` always names the next step.

### What step 3 checks

| Stage | What it checks | If it fails |
|---|---|---|
| **Gate 1 · Contract check** | Each sentence is word for word in the text of its PDF. Each value is in its sentence as a complete number (0.16 matches "$0.16"; 0.05 does not). For a change "from X to Y", the value must be Y. 167 checks. | The run stops. |
| **Gate 2 · Data check** | 42 checks that the exports are complete and consistent: row counts against START_HERE, duplicates, late records, mappings, batch controls, GL balance, opening balances, and each Stripe document's posting to NetSuite. | The run finishes but is **Not ready**. Every JE and billing document says "do not post". |
| **Four-way match** | 12 tests (T01–T12) for each customer. The billing test compares what the contract and metering support with what Stripe billed. The books test compares it with what NetSuite booked. Both cover usage and the platform billing periods that cover October. | A disagreement becomes a finding. |
| **Gate 3 · Math check** | A separate Python program recomputes 240 key numbers from the exports and the PDF text, without the engine or the terms file. Platform billing periods are checked by the engine only. | The run stops. |

Four more checks (C11, C19, C20, C21) follow steps 4 and 5. They never stop the run. They decide which approvals count. `outputs/checks.csv` lists all 46 checks. The flow chart `outputs/billing-battle-flow.html` shows what is at stake, draws the six steps, lists where people decide and the accounting rules the code applies, and explains every check.

## Run it

**In Claude Code.** Open Claude Code in this folder and ask:

> Run the October billing review.

The `billing-review` skill (`.claude/skills/billing-review/`) runs step 3. It reports the totals, the findings in priority order, the open items and what still needs sign-off. It takes about 40 seconds. Then ask questions. Claude answers from the files in `outputs/` and cites each source row by file and line.

| Ask Claude | What it shows |
|---|---|
| *Walk me through the Juniper Signal Works finding from the source evidence to the recommended action.* | The contract quote, the metering total, the Stripe line and the GL line, each cited by file and line. Then the fix. |
| *Why is there no October JE for Beacon Marsh?* | A billing fix that needs no revenue entry: the accrual already includes the late runs. |
| *Should we bill Willow Passage for workspace pa_676b6b455e0887?* | The judgment call: no verified owner, so no bill and no JE, only an exposure range. |
| *Rerun the review on break_test and tell me what it caught.* | The 5 planted faults, each caught by a check. |
| *What still needs sign-off?* | R1 and R2 status for each finding. |

Claude never signs off a line, never approves a finding and never edits an export. The skill forbids these actions, and Claude Code asks you before it edits any file.

**In a terminal (Mac or Linux).** Run `sh run.sh` in this folder.

| Exit code | Meaning |
|---|---|
| 0 | Ready. All three gates passed. |
| 3 | Not ready. A Gate 2 check failed, and the failing checks are printed. No approval counts. Fix the inputs and rerun. |
| 1 | Gate 1 or Gate 3 stopped the run. |
| 2 | No JavaScript runtime. Macs have one built in. On Linux, install Node. |

**In a browser (Mac or Windows, nothing to install).** Open `app/billing-review.html` and click **Load the October 2026 package**. The button loads `app/october-package.js`, a copy of `source/` and `reference/` that `sh run.sh` rebuilds on every October run. For another month, or after you change `reference/` without rerunning, choose the exports folder and the reference folder instead. The page runs the same engine, so it runs Gate 2 and the four-way match, but not Gate 1 or Gate 3. Run `sh run.sh` before anyone books an entry. The tabs are Summary, Four-way match, Findings, Review terms, Proposed fixes and Checks.

## October 2026 results

| | |
|---|---|
| Underbilled (October service) | **$6,835.53**: Juniper Signal Works $3,135.22, Yarrow Ridge $3,074.28, Meridian $526.03, Beacon Marsh $100.00 |
| Overbilled (October service) | **$3,096.80**: Cedar Harbor Labs |
| October revenue change | **+$3,638.73**: 4010 +$3,112.70, 4000 +$526.03, plus an incremental 1160 reclass of $526.03 |
| Conditional exposure (not booked) | $0.00 to $19,904.80: 49,762 runs on an unverified workspace × the highest contract rate ($0.40). The owner is unknown, so this is a ceiling, not a guess at the customer. If Product Operations verifies an owner, `unverified_usage_scenarios.csv` gives the added charge for each of the 30 customers, worked out the same way and listed by name: $390.48 to $19,904.80. It does not suggest an owner. |
| Platform billing | The invoices for the billing periods that cover October agree with the contracts for 29 of 30 customers. Meridian's $526.03 catch-up is missing (F-03). |
| Bridges | GL 4010 $74,831.90 → $77,944.60 expected. GL 4000 $93,764.36 → $94,290.39 expected |

Errors are ranked by priority:
- **Priority 1** recurs on every run until a billing setup is fixed (an amendment not loaded, a wrong price). The largest monthly cost comes first.
- **Priority 2** leaves October's books wrong, and its cause is not a known billing setting. Find the cause before the next run.
- **Priority 3** is a billing fix only. The books are already right.

| ID | Priority | Customer | What the four sources show | Billing fix (Nov issue date) | October JE |
|---|---|---|---|---|---|
| F-01 | 1 | Cedar Harbor Labs | Amendment AM-OF-2026-157 (allowance 30,000 → 45,000 from Oct 16) was never loaded to billing. The day-weighted allowance is 37,742. Billing used 30,000. | Credit note $3,096.80 | Dr 4010 / Cr 1150 $3,096.80 |
| F-02 | 1 | Juniper Signal Works | Billed $0.05 a run. The contract says $0.16. The same price ID billed $0.16 in September, and no document changed the rate. | Supplemental invoice $3,135.22 | Dr 1150 / Cr 4010 $3,135.22 |
| F-03 | 1 | Meridian Process Systems | Amendment AM-OF-2026-164 ($48K → $60K from Oct 16) was never loaded. The $526.03 catch-up was not billed, and the increment was not recognized. | Supplemental invoice $526.03 | Dr 2200 / Cr 4000 $526.03; Dr 1160 / Cr 2200 $526.03 |
| F-04 | 2 | Yarrow Ridge | 25,619 runs over the allowance, with no usage invoice and no accrual. | Late usage invoice $3,074.28 (none was issued) | Dr 1150 / Cr 4010 $3,074.28 |
| F-05 | 3 | Beacon Marsh | 1,000 runs for Oct 31 arrived on Nov 3, after the Nov 1 invoice. The Nov 5 accrual already includes them. | Supplemental invoice $100.00 | **None.** The books are already right. The $100 left in 1150 clears when the invoice posts. |
| F-06 | Open | Workspace pa_676b6b455e0887 | 49,762 runs with no verified owner (MSG-2026-131). Not mapped to any customer. | None | None. Product Operations must verify the owner. |
| F-07 to F-13 | — | Explained | The void Alder credit. Zephyr's approved $100 concession, applied once. The Westhaven duplicate row, excluded. Aspen Vale, under its allowance. Silver Current and Timberline, added up correctly. Willow's $250 request, not approved. | None | None |

If they are not fixed before the Dec 1 run, the priority 1 errors repeat every month. At October volume, Cedar Harbor is overbilled $6,000.00 a month, Juniper Signal Works is underbilled $3,135.22, and Meridian is underbilled $1,000.00.

Follow-ups for later service (`followups.csv`):
- Meridian's Nov 1 platform invoice is $4,000 against $5,000.
- Before the Dec 1 run, load both amendments into Stripe and correct the Juniper Signal Works price from $0.05 to $0.16. Otherwise the same errors repeat on November service.
- Willow Passage has no verified product account, so its October usage cannot be measured (check C05). Product Operations should confirm its product account.
- Add an increment element of $10,520.55 to Meridian's revenue plan ($12,000/yr × 320/365, Oct 16, 2026 to Sep 1, 2027), with the base unchanged.

The files in `outputs/` are `findings.csv`, `proposed_jes.csv`, `proposed_billing_corrections.csv`, `four_way_match.csv`, `checks.csv`, `followups.csv`, `unverified_usage_scenarios.csv`, `summary.csv` and `results.json`. Each finding lists its reasons and its evidence. A single source row is cited by file and CSV line (the line number is the Excel row number). A usage total is cited by product account and record count.

## Steps 4 to 6: sign off, approve, post

The code does not do the review. It enforces it.

4. **Sign off (reviewer).** Open the app and go to **Review terms**. Enter your initials. The tab lists the 31 lines that need sign-off: every line a finding relies on, and every line Claude read. The other 104 lines are parser-read terms of customers whose four sources agree, and Gates 1 and 3 cover them. For each line, open the PDF link, check the term, value and dates, and tick the box. Download the changed file from the yellow banner and replace it in `reference/`.
5. **Approve (Controller, a different person).** Run `sh run.sh` so the October package holds the new file, then reload the app and load the month. On each finding, choose a decision and enter your initials. Download `decisions.csv` from the banner and replace it in `reference/`.
6. **Rerun and post (reviewer).** Run `sh run.sh` again. A JE or billing document shows **Approved by XX on date** only when all four rules hold. Book those JEs to October and issue those documents with a November date.

| Rule | If it fails |
|---|---|
| Every extracted line behind the finding is reviewed (R1) | The finding is **Provisional**, and an approval is **Blocked** |
| The approver did not review those lines | **Blocked** (check C20, segregation of duties) |
| The amounts are the ones that were approved | **Stale**: decide again (check C21) |
| The run is ready: no Gate 2 check failed | **Blocked**, and every JE and billing document says "Not ready: do not post" |

Sign off in the app, not in Excel. Excel changes the dates when it saves, and check C22 then marks the run Not ready. The submitted files hold no sign-offs, because those belong to the people doing the review. Known limit: initials are typed, not tied to a login.

## Next month

Each month gets its own folder, so October's files are never overwritten and October can always be rerun exactly. October stays where it is (`source/`, `reference/`, `work/`, `outputs/`) as the worked example.

```
months/2026-11/exports/     step 1: the new package, as downloaded (never edit it)
months/2026-11/reference/   step 2: a copy of last month's reference/, then updated
months/2026-11/text/        step 2: the text of this month's PDFs
months/2026-11/outputs/     step 3: the results
```

1. **Load.** Make the folder. Put the package in `exports/`. Copy last month's `reference/` into `reference/`, and empty its `decisions.csv` (keep the header).
2. **Read and run.** Ask Claude Code: *"Run the billing review on months/2026-11."* Claude does these steps:
   - It extracts the text of every PDF in the package into `text/`.
   - It updates `run_config.json` (period, cutoff, row counts) from the new START_HERE.
   - It drafts lines for new contract documents only, and redrafts `approvals.csv` from the new messages.
   - It runs `sh run.sh months/2026-11/exports months/2026-11/reference months/2026-11/outputs months/2026-11/text`.
3. **Sign off, approve, post.** Do steps 4 to 6 as above. In the app, choose `months/2026-11/exports` and `months/2026-11/reference`. The app's PDF links open October's files. For another month, open the PDF from its `exports/` folder.

**Limit of Gate 3 on a new month.** The independent recompute reads the contract text with its own rules. They cover this package's wording: the order-form template, two amendment sentences (an allowance change and a platform-rate change), one amendment per customer, and the Controller's approval sentence. Other wording is reported as "no recompute rule", and the numbers it affects differ, so the run stops. Someone then adds a rule to `work/scripts/oracle_check.py`. The engine itself reads the reviewed terms, so it needs no change.

Claude needs `pypdf` to read new PDFs. Install it once with `python3 -m venv .venv && .venv/bin/pip install pypdf==7.0.1`. Nothing else needs installing.

## How you know the numbers are right

| Test | Command | Proves |
|---|---|---|
| Full run | `sh run.sh` | All 3 gates pass on October. The engine and the recompute agree on 240 of 240 numbers. |
| Break test | `sh run.sh break_test reference outputs/break_test` | All 5 injected faults are caught (`break_test/FAULTS.md`). The run exits with code 3. |
| Gate 1 misreads | `python3 -I work/scripts/gate1_misread_test.py` | A misread value stops the run: 6 misreads (a moved decimal, a dropped digit, the old value of a change) and 6 stops. |
| Review gates | `python3 -I work/scripts/review_gate_test.py` | Steps 4 and 5 block what they should, a run that is Not ready blocks every approval, and signing the 31 required lines clears R1 (10 tests on temporary copies, with test initials). |

Each price has more than one witness. T03 compares the contract with Stripe. T04 compares this month's Stripe price with last month's, without the extracted terms, so a price that changed with no contract document is flagged. A misread that happens to match a Stripe price that was already wrong before September would pass T03 and T04. Gate 1 (the value must be in its quote) and Gate 3 (recomputed from the contract text) catch that case.

## Policy choices (from START_HERE)
- Platform revenue is actual service days ÷ 365 for each component (base kept, increment added), each rounded once. The billing periods that cover October are reconciled separately from revenue.
- Usage: verified accounts are added up before one calendar-month allowance is applied. Partial months and amendments are weighted by days and rounded once. The charge is rounded once.
- Contract asset: reverse the prior reclass, recompute 2200 for each customer, and propose only the increment. Customers are never netted, and usage is never netted against platform.
- Credits: issued notes only. A November credit reduces AR and 1150, never revenue a second time. A request is not an approval.
- Proposed billing documents use November issue dates. October-service corrections post to Oct 2026. Nothing is posted or issued.

## Codes
- **Steps 1–6:** the process at the top of this page.
- **Gate 1, Gate 2, Gate 3:** the three gates inside step 3.
- **C01–C23:** the checks. Gate 2 is C01–C10, C12–C18, C22 and C23. C11 and C19–C21 follow steps 4 and 5. The app's Checks tab and the flow chart explain each one.
- **T01–T12:** the four-way match tests. Each finding lists the tests that fired and why.
- **R1:** a reviewer signs off a line read from a PDF (step 4). **R2:** the Controller decides a finding (step 5).
- **Priority 1–3:** the order of the errors (see October 2026 results).
- **F-01 to F-13:** the findings of this run. A number can change between runs, so each finding also has a stable key, for example `2026-10|437384|Usage|Error`.

## Folders
- `source/`: the October package, untouched (step 1).
- `reference/`: the reviewed inputs: contract terms, message approvals, Controller decisions and `run_config.json` (steps 2, 4 and 5).
- `run.sh`: the one command (step 3).
- `app/`: `billing-review.html` (the review page), `engine.js` (the engine), `cli.js` (runs the engine from the command line) and `october-package.js` (October's `source/` and `reference/` files for the page's Load button; built by `work/scripts/build_app_package.py`, which `run.sh` calls).
- `outputs/`: the October results and the flow chart page.
- `work/scripts/`: the gates, the recompute, the tests, the order-form parser (`build_terms.py`) and the PDF text extractor. `work/contract_text/` and `work/source_text/` hold October's PDF text. `work/explore/` holds the one-off data profiling scripts and the record of Claude's first October message draft.
- `break_test/`: the package with 5 injected faults.
- `.claude/skills/billing-review/`: the Claude runbook.
