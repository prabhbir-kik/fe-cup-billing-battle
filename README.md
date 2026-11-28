# RelayCloud Billing Review — Finance Engineer Cup II, Round 1

A month-end review that checks each customer four ways: **contract ↔ metering ↔ Stripe ↔ NetSuite**. Every disagreement becomes a finding with its evidence and a proposed fix. A billing fix uses a November issue date. Where the October books are wrong, there is also a proposed October JE. Nothing is posted or issued: people sign off, then book.

To see how it works, open `outputs/billing-battle-flow.html` in a browser. It shows the monthly run and explains every check.

## 1. Run the October review

### Option A · Browser only (Mac or Windows, nothing to install)
1. In the project folder, open `app/billing-review.html` in Chrome, Edge, Safari or Firefox.
2. Under **Exports folder**, choose the `source` folder. Under **Reference folder**, choose the `reference` folder.
   Chrome or Edge may ask "Upload files to this site?". The page reads the files in your browser only and sends nothing anywhere.
3. When all files are loaded, the bar at the top turns green: **Ready for review**. Start with **Summary**, then **Findings**.

The browser runs the engine and its checks. It does not run Gate 1 (quote check) or Gate 3 (independent recompute). Use Option B for the full run before anyone books an entry.

### Option B · One command (Mac or Linux)
1. Open **Terminal** (Finder → Applications → Utilities → Terminal).
2. Type `cd ` (with a space), drag the project folder onto the Terminal window, then press Return.
3. Paste this line and press Return:
   ```
   sh run.sh
   ```
4. Read the last lines. **Inputs OK** and **Done.** mean every gate passed. The results are in `outputs/`.

| Exit code | Meaning |
|---|---|
| 0 | Ready. All gates passed. |
| 3 | The run finished but is **Not ready**. The failing checks are printed. Fix them before you use the numbers. |
| 1 | A gate stopped the run: a quote is not in its PDF, or the recompute disagrees with the engine. |
| 2 | No JavaScript runtime. Macs have one built in; on Linux, install Node. |

On Windows, use Option A. (`run.sh` also runs under Git Bash or WSL with Node.)

### Option C · Claude Code
Open Claude Code in this folder and ask *"run the billing review"*. The `billing-review` skill reads any new contracts and messages, then calls `run.sh`. Claude can also answer questions through a read-only MCP server; see section 6.

## 2. October 2026 results

| | |
|---|---|
| Underbilled (October service) | **$6,835.53**: Juniper Signal Works $3,135.22, Yarrow Ridge $3,074.28, Meridian $526.03, Beacon Marsh $100.00 |
| Overbilled (October service) | **$3,096.80**: Cedar Harbor Labs |
| October revenue change | **+$3,638.73**: 4010 +$3,112.70, 4000 +$526.03, plus an incremental 1160 reclass of $526.03 |
| Conditional exposure (not booked) | $0.00 to $19,904.80: 49,762 runs on an unverified workspace |
| Bridges | GL 4010 $74,831.90 → $77,944.60 expected; GL 4000 $93,764.36 → $94,290.39 expected |

| ID | Customer | What the four sources show | Billing fix (Nov issue date) | October JE |
|---|---|---|---|---|
| F-01 | Juniper Signal Works | Billed $0.05 a run; the contract says $0.16. The same price ID billed $0.16 in September, and no document changed the rate. | Supplemental invoice $3,135.22 | Dr 1150 / Cr 4010 $3,135.22 |
| F-02 | Cedar Harbor Labs | Amendment AM-OF-2026-157 (allowance 30,000 → 45,000 from Oct 16) was never loaded to billing. The day-weighted allowance is 37,742; billing used 30,000. | Credit note $3,096.80 | Dr 4010 / Cr 1150 $3,096.80 |
| F-03 | Yarrow Ridge | 25,619 runs over the allowance, with no usage invoice and no accrual. | Usage invoice $3,074.28 | Dr 1150 / Cr 4010 $3,074.28 |
| F-04 | Meridian Process Systems | Amendment AM-OF-2026-164 ($48K → $60K from Oct 16) was never loaded. The $526.03 catch-up was not billed, and the increment was not recognized. | Supplemental invoice $526.03 | Dr 2200 / Cr 4000 $526.03; Dr 1160 / Cr 2200 $526.03 |
| F-05 | Beacon Marsh | 1,000 runs for Oct 31 arrived on Nov 3, after the Nov 1 invoice. The Nov 5 accrual already includes them. | Supplemental invoice $100.00 | **None.** The books are already right; the $100 left in 1150 clears when the invoice posts. |
| F-06 | Workspace pa_676b6b455e0887 | 49,762 runs with no verified owner (MSG-2026-131). Not mapped to any customer, including Willow Passage. | None | None. Product Operations must verify the owner. |
| F-07 to F-13 | Explained | The void Alder credit; Zephyr's approved $100 concession, applied once; the Westhaven duplicate row, excluded; Aspen Vale, under its allowance; Silver Current and Timberline, aggregated correctly; Willow's $250 request, not approved. | None | None |

Follow-ups for later service: Meridian's Nov 1 platform invoice is $4,000 against $5,000; load both amendments and fix the Juniper Signal Works price before the Dec 1 run; add an increment element to Meridian's revenue plan, with the base unchanged.

Files in `outputs/`: `findings.csv`, `proposed_jes.csv`, `proposed_billing_corrections.csv`, `four_way_match.csv`, `checks.csv`, `followups.csv`, `summary.csv`, `results.json`. Each finding cites its file and CSV line; the line number is the Excel row number.

## 3. Sign off (R1) and approve (R2)

Claude drafts the reference lines and the engine proposes every fix. Nothing counts as approved until two different people sign off. The code does not do the review; it enforces it.

1. **Reviewer (revenue accountant):** open the app and go to **Review terms**. Enter your initials. Keep the filter on *Lines behind findings that need action*. For each line, open the source link, check the term, value, unit and dates against the PDF, and tick the box.
2. **Reviewer:** in the yellow banner, download `contract_terms.csv` and `approvals.csv`. If your browser names a file `contract_terms (1).csv`, rename it to the exact name. Replace the files in `reference/`.
   Do not open and save reference files in Excel. Excel changes the dates when it saves, and check C22 then stops the run.
3. **Controller (a different person):** open the app with `source` and the updated `reference` folder. On each finding that needs action, choose a decision, enter initials and add a note.
4. **Controller:** download `decisions.csv` from the banner and replace `reference/decisions.csv`.
5. **Anyone:** rerun `sh run.sh`. A JE or billing document shows **Approved by XX on date** only when every rule below holds.

| Rule | If it fails |
|---|---|
| Every AI-read line behind the finding is reviewed (R1) | The finding is **Provisional**, and an approval is **Blocked** |
| The approver did not review those lines | **Blocked** (check C20, segregation of duties) |
| The amounts are the ones that were approved | **Stale**: decide again (check C21) |

Edits stay in your browser until you download the files; the app shows a banner until then. The submitted files hold no sign-offs or approvals, because those belong to the people doing the review.

Known limit: initials are typed, not tied to a login. In production, the sign-offs would come from the team's identity system or from version-control commits.

## 4. Run next month

| | Files | What to do |
|---|---|---|
| **Replace** | The 12 export CSVs, `contracts/`, `billing_followups.pdf`, `START_HERE.pdf` | Put them in a new folder, for example `exports/2026-11/`. Never edit them. |
| **Edit** | `reference/run_config.json` | Set `period`, `cutoff`, `expected_row_counts` and `expected_usage.unique_records` from the new START_HERE. |
| **Add to** | `reference/contract_terms.csv` | Add lines only for new contract documents. Claude drafts them with verbatim quotes, and the reviewer signs them off (R1). |
| **Redraft** | `reference/approvals.csv` | One row for each message in the new month that approves, requests, voids or holds something. |
| **Keep** | `reference/decisions.csv` | New rows are added for the new period. Earlier months stay as they were. |
| **Never edit** | `app/`, `work/scripts/`, `source/` | |

1. **One-time setup** to read new PDFs:
   ```
   python3 -m venv .venv && .venv/bin/pip install pypdf==7.0.1
   ```
2. **Extract the text** of the new contracts and messages:
   ```
   .venv/bin/python -I work/scripts/pdftext.py exports/2026-11/contracts work/contract_text
   .venv/bin/python -I work/scripts/pdftext.py exports/2026-11 work/source_text
   ```
   The second line replaces last month's `billing_followups.txt`.
3. **Draft the reference lines:** ask Claude Code to "run the billing review on exports/2026-11". It drafts the new lines, or you can add them by hand.
4. **Run into a new output folder**, so last month's results stay as they are:
   ```
   sh run.sh exports/2026-11 reference outputs/2026-11
   ```
5. **Sign off and approve** (section 3).

## 5. How you know the numbers are right

1. **AI reads, and code checks what it read.** Claude drafts `reference/contract_terms.csv` (125 term lines) and `reference/approvals.csv` (10 messages), with page and quote. Gate 1 (`verify_reference.py`) confirms that every quote is word for word in its PDF and every value appears in its quote: 167 checks.
2. **Every number has two witnesses.** The price test compares the contract with Stripe. Test T04 compares this month's price with last month's and does not use the extracted terms at all.
3. **The math is computed twice.** `app/engine.js` (JavaScript, integer cents) and `work/scripts/oracle_check.py` (Python `Decimal`, no shared code) agree on 240 of 240 numbers. The recompute reads the CSVs and the PDF text, not the engine or `contract_terms.csv`.
4. **Gates run before findings.** 45 checks cover file layout and row counts against START_HERE, date formats, usage de-duplication, daily batch controls for all 61 days, GL balance, opening balances, the plan-to-GL join, the prior-month accrual release, and the human review. Any failure marks the run Not ready.
5. **The checks are proven to fire.** `break_test/` is the same package with 5 injected faults (`break_test/FAULTS.md`). `sh run.sh break_test reference outputs/break_test` flags each one, prints the failing checks and exits with code 3.

| Test | Command | Proves |
|---|---|---|
| Full run | `sh run.sh` | All 3 gates pass on October |
| Break test | `sh run.sh break_test reference outputs/break_test` | All 5 injected faults are caught |
| Review gates | `python3 -I work/scripts/review_gate_test.py` | R1 and R2 block what they should (7 tests, temporary copies, test initials) |
| MCP server | `python3 -I work/scripts/mcp_smoke_test.py` | The server is read-only and safe (24 checks) |

## 6. Use it from Claude (MCP, read-only)
`mcp/billing_review_server.py` is a read-only MCP server with six tools: `run_review`, `list_findings`, `get_finding`, `list_checks`, `get_source_row` and `get_review_status`. It needs only the Python standard library. It runs `run.sh` into a temporary folder and reads only folders inside this project. It has no tool to approve, sign off or edit anything.
- **Claude Code:** open Claude Code in this folder. `.mcp.json` registers the server. Approve `billing-review` once when Claude Code asks, then ask "run the billing review and explain F-01".
- **Claude Desktop:** add this entry to `~/Library/Application Support/Claude/claude_desktop_config.json`, then restart Claude Desktop. Use the output of `which python3` as `command`.
  `{"mcpServers": {"billing-review": {"command": "/ABSOLUTE/PATH/TO/python3", "args": ["-I", "/ABSOLUTE/PATH/TO/fe-cup-billing-battle/mcp/billing_review_server.py"]}}}`

## Policy choices (from START_HERE)
- Platform revenue is actual service days ÷ 365 for each component (base kept, increment added), each rounded once. The billing periods that cover October are reconciled separately from revenue.
- Usage: verified accounts are added up before one calendar-month allowance. Partial months and amendments are weighted by days and rounded once. The charge is rounded once.
- Contract asset: reverse the prior reclass, recompute 2200 for each customer, and propose only the increment. Customers are never netted, and usage is never netted against platform.
- Credits: issued notes only. A November credit reduces AR and 1150, never revenue a second time. A request is not an approval.
- Proposed billing documents use November issue dates. October-service corrections post to Oct 2026. Nothing is posted or issued.

## Folder
- `source/`: the contestant package, untouched.
- `reference/`: the reviewed inputs the team maintains: contract terms, message approvals, Controller decisions (`decisions.csv`) and `run_config.json`.
- `app/billing-review.html`: **the app to use.** Open it from disk and choose the folders. `app/engine.js` is the engine, and `app/cli.js` runs it from the command line.
- `outputs/`: the results. `outputs/site/` is the same app with the October data bundled; it loads by itself only when served over HTTP (`python3 -m http.server` in that folder). `outputs/artifact/` is a copy for a hosted page and cannot save files.
- `work/`: build and verification scripts, and the extracted PDF text.
- `break_test/`: the package with injected faults.
- `mcp/`: the read-only MCP server.
- `.claude/skills/billing-review/`: the Claude runbook.
