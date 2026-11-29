# RelayCloud Billing Review — Finance Engineer Cup II, Round 1

For each customer, this review checks that four sources agree: **contract ↔ metering ↔ Stripe ↔ NetSuite**. Each disagreement becomes a finding. A finding comes with its evidence, a proposed billing fix (November issue date) and, where October's books are wrong, a proposed October JE. Nothing is posted or issued.

**A parser and Claude read the documents. Code does every calculation. People approve.**

## How it works

1. **Get the package.** It holds 12 CSV exports (Salesforce, metering, Stripe, NetSuite), the contract PDFs and the Controller's messages. `source/` is October 2026, untouched.
2. **The terms are read from the PDFs.** A parser reads the 30 standard order forms, which share one template. Claude reads the 2 amendments and the Controller's messages. This is the only AI step. Each term (allowance, rate, fee, dates) goes into `reference/contract_terms.csv`, and each approval or request goes into `reference/approvals.csv`. Next to each value is the exact sentence it came from.
3. **Gate 1 checks what was read.** Each sentence must appear word for word in the text extracted from its PDF. Each value must appear in its sentence as a whole number; for a change "from X to Y", the value must be Y. There are 167 checks. If one fails, the run stops.
4. **Gate 2: the engine does the math.** For each customer, it works out what should have been billed and booked. It then compares the result with Stripe and NetSuite, for usage and for the platform billing periods that cover October. Before any finding counts, 45 checks run: row counts against START_HERE, duplicates, late records, mappings, GL balance, opening balances and sign-offs. That is 22 kinds of check; the file checks repeat for each file.
5. **Gate 3 checks the engine.** A separate Python script recomputes 240 key numbers from the raw files without the engine or the terms table. For each customer, it covers runs, allowance, expected and billed usage, GL 4010, expected platform revenue, GL 4000 and the 1160 target, plus the unverified usage. Platform billing periods are checked by the engine only. If any number differs, the run stops.
6. **People sign off.** A reviewer initials the 31 lines that need it (R1): every line a finding relies on, and every line Claude read. The other 104 lines are parser-read terms of customers whose four sources agree, and Gates 1 and 3 cover them. Then the Controller, a different person, approves or rejects each finding (R2). Until both happen, every fix stays **Proposed**.

C01–C22 are the checks and T01–T12 are the match tests on each finding. The app's Checks tab and the flow chart explain each one.

`sh run.sh` runs steps 3 to 5 in a few seconds. For a picture of the flow and an explanation of every check, open `outputs/billing-battle-flow.html` in a browser.

## 1. Run it in Claude Code

1. Open Claude Code in this folder.
2. Ask:

   > Run the October billing review.

   The `billing-review` skill (`.claude/skills/billing-review/`) runs `sh run.sh` and reports the result: totals, findings, open items and what still needs sign-off. It takes about 40 seconds.

Then ask questions. Claude answers from the files in `outputs/` and the source rows they cite:

| Ask Claude | What it shows |
|---|---|
| *Walk me through F-01 from the source evidence to the recommended action.* | The contract quote, the metering total, the Stripe line and the GL line, each cited by file and line. Then the fix. |
| *Why is there no October JE for Beacon Marsh?* | A billing fix that needs no revenue entry: the accrual already includes the late runs. |
| *Should we bill Willow Passage for workspace pa_676b6b455e0887?* | The judgment call: no verified owner, so no bill and no JE, only an exposure range. |
| *Rerun the review on break_test and tell me what it caught.* | The 5 planted faults, each caught by a check. |
| *What still needs sign-off?* | R1 and R2 status for each finding. |

Claude never signs off a line, never approves a finding, and never edits an export. The skill forbids these actions, and Claude Code asks you before it edits any file.

## 2. Run it without Claude

**Terminal (Mac or Linux):** `cd` into this folder and run `sh run.sh`. **Inputs OK** and **Done.** mean all three gates passed. Results go to `outputs/`.

| Exit code | Meaning |
|---|---|
| 0 | Ready. All gates passed. |
| 3 | The run finished but is **Not ready**. It prints the failing checks. Every JE and billing document says "Not ready: do not post", and no approval counts. Fix the inputs and rerun. |
| 1 | A gate stopped the run: a quote is not in its PDF, or the recompute disagrees. |
| 2 | No JavaScript runtime. Macs have one built in. On Linux, install Node. |

**Browser (Mac or Windows, nothing to install):** open `app/billing-review.html`. Choose the `source` folder, then the `reference` folder. The browser runs the same engine and its checks, but not Gate 1 or Gate 3. Run `sh run.sh` before anyone books an entry.

The app has six tabs: Summary, Four-way match, Findings, Review terms (R1), Proposed fixes, and Checks.

## 3. October 2026 results

| | |
|---|---|
| Underbilled (October service) | **$6,835.53**: Juniper Signal Works $3,135.22, Yarrow Ridge $3,074.28, Meridian $526.03, Beacon Marsh $100.00 |
| Overbilled (October service) | **$3,096.80**: Cedar Harbor Labs |
| October revenue change | **+$3,638.73**: 4010 +$3,112.70, 4000 +$526.03, plus an incremental 1160 reclass of $526.03 |
| Conditional exposure (not booked) | $0.00 to $19,904.80: 49,762 runs on an unverified workspace × the highest contract rate ($0.40). The owner is unknown, so this is a ceiling, not a guess at the customer. |
| Platform billing | The invoices for the billing periods that cover October agree with the contracts for 29 of 30 customers. Meridian's $526.03 catch-up is missing (F-03). |
| Bridges | GL 4010 $74,831.90 → $77,944.60 expected. GL 4000 $93,764.36 → $94,290.39 expected |

Errors are ranked by priority, then by amount. **Priority 1** recurs on every run until a billing setup is fixed (an amendment not loaded, a wrong price). **Priority 2** is a one-off error that also leaves October's books wrong. **Priority 3** is a one-off billing fix; the books are already right.

| ID | Priority | Customer | What the four sources show | Billing fix (Nov issue date) | October JE |
|---|---|---|---|---|---|
| F-01 | 1 | Juniper Signal Works | Billed $0.05 a run. The contract says $0.16. The same price ID billed $0.16 in September, and no document changed the rate. | Supplemental invoice $3,135.22 | Dr 1150 / Cr 4010 $3,135.22 |
| F-02 | 1 | Cedar Harbor Labs | Amendment AM-OF-2026-157 (allowance 30,000 → 45,000 from Oct 16) was never loaded to billing. The day-weighted allowance is 37,742. Billing used 30,000. | Credit note $3,096.80 | Dr 4010 / Cr 1150 $3,096.80 |
| F-03 | 1 | Meridian Process Systems | Amendment AM-OF-2026-164 ($48K → $60K from Oct 16) was never loaded. The $526.03 catch-up was not billed, and the increment was not recognized. | Supplemental invoice $526.03 | Dr 2200 / Cr 4000 $526.03; Dr 1160 / Cr 2200 $526.03 |
| F-04 | 2 | Yarrow Ridge | 25,619 runs over the allowance, with no usage invoice and no accrual. | Usage invoice $3,074.28 | Dr 1150 / Cr 4010 $3,074.28 |
| F-05 | 3 | Beacon Marsh | 1,000 runs for Oct 31 arrived on Nov 3, after the Nov 1 invoice. The Nov 5 accrual already includes them. | Supplemental invoice $100.00 | **None.** The books are already right. The $100 left in 1150 clears when the invoice posts. |
| F-06 | Open | Workspace pa_676b6b455e0887 | 49,762 runs with no verified owner (MSG-2026-131). Not mapped to any customer, including Willow Passage, whose own October usage cannot be measured (no verified product account, check C05). | None | None. Product Operations must verify the owner, and Willow's product account. |
| F-07 to F-13 | — | Explained | The void Alder credit. Zephyr's approved $100 concession, applied once. The Westhaven duplicate row, excluded. Aspen Vale, under its allowance. Silver Current and Timberline, added up correctly. Willow's $250 request, not approved. | None | None |

Follow-ups for later service (`followups.csv`):
- Meridian's Nov 1 platform invoice is $4,000 against $5,000.
- Before the Dec 1 run, load both amendments into Stripe and correct the Juniper Signal Works price from $0.05 to $0.16. Otherwise the same errors repeat on November service.
- Add an increment element of $10,520.55 to Meridian's revenue plan ($12,000/yr × 320/365, Oct 16, 2026 to Sep 1, 2027), with the base unchanged.

The files in `outputs/` are `findings.csv`, `proposed_jes.csv`, `proposed_billing_corrections.csv`, `four_way_match.csv`, `checks.csv`, `followups.csv`, `summary.csv` and `results.json`. Each finding cites its file and CSV line, and the line number is the Excel row number.

## 4. Sign off (R1) and approve (R2)

The code does not do the review. It enforces it.

1. **Reviewer:** open the app and go to **Review terms**. Enter your initials. The tab lists the 31 lines that need sign-off. For each line, open the PDF link, check the term, value and dates, and tick the box. Download the changed file from the yellow banner and replace it in `reference/`.
2. **Controller (a different person):** reload the app. On each finding, choose a decision and enter your initials. Download `decisions.csv` from the banner and replace it in `reference/`.
3. **Anyone:** run `sh run.sh` again. A JE or billing document shows **Approved by XX on date** only when all four rules hold:

| Rule | If it fails |
|---|---|
| Every extracted line behind the finding is reviewed (R1) | The finding is **Provisional**, and an approval is **Blocked** |
| The approver did not review those lines | **Blocked** (check C20, segregation of duties) |
| The amounts are the ones that were approved | **Stale**: decide again (check C21) |
| The run is ready: no check failed | **Blocked**, and every JE and billing document says "Not ready: do not post" |

Sign off in the app, not in Excel. Excel changes the dates when it saves, and check C22 then stops the run. The submitted files hold no sign-offs, because those belong to the people doing the review. Known limit: initials are typed, not tied to a login.

## 5. Run next month

Each month gets its own folder, so October's files are never overwritten and October can always be rerun exactly. October stays where it is (`source/`, `reference/`, `work/`, `outputs/`) as the worked example.

```
months/2026-11/exports/     the new package, as downloaded (never edit it)
months/2026-11/reference/   a copy of last month's reference/, then updated
months/2026-11/text/        the text of this month's PDFs
months/2026-11/outputs/     the results
```

1. Make the folder. Put the package in `exports/`. Copy last month's `reference/` into `reference/`, and empty its `decisions.csv` (keep the header).
2. Ask Claude Code: *"Run the billing review on months/2026-11."* Claude does these steps:
   - It extracts the text of every PDF in the package into `text/`.
   - It updates `run_config.json` (period, cutoff, row counts) from the new START_HERE.
   - It drafts lines for new contract documents only, and redrafts `approvals.csv` from the new messages.
   - It runs `sh run.sh months/2026-11/exports months/2026-11/reference months/2026-11/outputs months/2026-11/text`.
3. Sign off and approve (section 4). In the app, choose `months/2026-11/exports` and `months/2026-11/reference`. The app's PDF links open October's files; for another month, open the PDF from its `exports/` folder.

Claude needs `pypdf` to read new PDFs. Install it once with `python3 -m venv .venv && .venv/bin/pip install pypdf==7.0.1`. Nothing else needs installing.

## 6. How this meets the judging criteria

| Criterion | What the build does | Where to see it |
|---|---|---|
| **ACCT'G INTEL** (25) | <ul><li>Each amendment changes only the terms it names.</li><li>Partial months are weighted by days (Cedar Harbor's allowance: 37,742).</li><li>A platform increment is added to the base, not substituted for it (Meridian).</li><li>A request is not an approval (Willow's $250).</li><li>Each finding keeps the billing fix and the October JE separate. F-05 is a billing fix with no JE.</li><li>Underbilling, overbilling and exposure are never added together.</li><li>Errors are ranked by priority: first those that recur until a billing setup is fixed, then one-off errors that leave October's books wrong, then one-off billing fixes. Each action names its team.</li><li>Later-service issues are listed as follow-ups.</li></ul> | Findings tab, `findings.csv`, `followups.csv` |
| **BUILD** (25) | <ul><li>Run it with one question to Claude, one command (`sh run.sh`), or a browser page with nothing to install.</li><li>It reruns on a new month from a new folder and a new `run_config.json`.</li><li>Sign-off covers the 31 lines that matter, not all 135.</li><li>A fresh clone reproduces every committed output byte for byte.</li></ul> | Sections 1, 2 and 5 |
| **DATA** (20) | <ul><li>Mappings: Salesforce ↔ Stripe ↔ NetSuite ↔ product accounts, with effective dates (C03, C04, C13).</li><li>Platform billing: the billing periods that cover October are reconciled to Stripe, and revenue is allocated by days ÷ 365.</li><li>The unverified workspace is not forced onto a customer. A customer with no verified account shows "Not measurable", not zero.</li><li>Usage: de-duplicated (C06), population agreed to START_HERE (C07), close cutoff (C08), daily batch controls for all 61 days (C09), and late ingestion (T06).</li><li>Ledger: every GL entry balances (C14), opening balances (C16), the revenue plan joins the GL (C17), the prior-month accrual is released (C18), and the revenue bridges tie.</li></ul> | Checks tab, `checks.csv`, Four-way match tab |
| **CONTROLS** (15) | <ul><li>Completeness: row counts (C02), every contract document has terms (C10), formats (C22).</li><li>Tracing: every finding cites file:line and shows its calculation. Every extracted value carries a verbatim quote. Gate 1 checks the quote and the value, and a test proves that a misread value stops the run. Gate 3 recomputes 240 key numbers.</li><li>Uncertainty is visible: Open findings, an exposure range, and Provisional and Not ready states.</li><li>Duplicates are stopped: the duplicate usage row is excluded once, an issued credit is netted so it is not proposed again (Zephyr), a void credit has no effect (Alder), and a billing fix whose revenue is already accrued gets no JE (Beacon Marsh).</li><li>Unsupported fixes are stopped: no entry for usage with no verified owner, and none for unapproved requests.</li><li>R1 and R2 are enforced, with segregation of duties and stale-approval checks (C11, C19–C21). R1 covers every line a finding relies on and every line Claude read.</li><li>The break test proves the checks fire.</li></ul> | Checks tab, section 4, section 7 |
| **STACK** (15) | <ul><li>Claude reads only what a parser cannot (the amendments and the messages) and explains results. It never produces a number.</li><li>The engine is one JavaScript file with no dependencies (`app/engine.js`). The browser and the command line both use it.</li><li>The gates and the recompute use the Python standard library only.</li><li>There is no database, no server, no connector layer and no build step. Claude reads the output files directly.</li></ul> | `app/`, `work/scripts/` |

## 7. How you know the numbers are right

| Test | Command | Proves |
|---|---|---|
| Full run | `sh run.sh` | All 3 gates pass on October. The engine and the recompute agree on 240 of 240 numbers. |
| Break test | `sh run.sh break_test reference outputs/break_test` | All 5 injected faults are caught (`break_test/FAULTS.md`). The run exits with code 3. |
| Gate 1 misreads | `python3 -I work/scripts/gate1_misread_test.py` | A misread value stops the run: 6 misreads (a moved decimal, a dropped digit, the old value of a change) and 6 stops. |
| Review gates | `python3 -I work/scripts/review_gate_test.py` | R1 and R2 block what they should, a run that is Not ready blocks every approval, and signing the 31 required lines clears R1 (10 tests on temporary copies, with test initials). |

Two witnesses for each price: the price test compares the contract with Stripe. Test T04 compares this month's Stripe price with last month's and does not use the extracted terms at all. A wrong extraction and a wrong Stripe price cannot both pass.

## Policy choices (from START_HERE)
- Platform revenue is actual service days ÷ 365 for each component (base kept, increment added), each rounded once. The billing periods that cover October are reconciled separately from revenue.
- Usage: verified accounts are added up before one calendar-month allowance is applied. Partial months and amendments are weighted by days and rounded once. The charge is rounded once.
- Contract asset: reverse the prior reclass, recompute 2200 for each customer, and propose only the increment. Customers are never netted, and usage is never netted against platform.
- Credits: issued notes only. A November credit reduces AR and 1150, never revenue a second time. A request is not an approval.
- Proposed billing documents use November issue dates. October-service corrections post to Oct 2026. Nothing is posted or issued.

## Folder
- `source/`: the contestant package, untouched.
- `reference/`: the reviewed inputs: contract terms, message approvals, Controller decisions and `run_config.json`.
- `app/`: `billing-review.html` (the review page), `engine.js` (the engine) and `cli.js` (runs the engine from the command line).
- `run.sh`: the one command (Gate 1, engine, Gate 3).
- `outputs/`: the October results and the flow chart page.
- `work/scripts/`: the gates, the recompute, the tests and the term-drafting helpers. `work/contract_text/` and `work/source_text/` hold the text extracted from the PDFs. `work/explore/` holds the one-off data profiling scripts.
- `break_test/`: the package with 5 injected faults.
- `.claude/skills/billing-review/`: the Claude runbook.
