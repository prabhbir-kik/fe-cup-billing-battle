#!/usr/bin/env python3
"""Read-only MCP server (stdio) for the RelayCloud billing review.

It exposes the existing pipeline to an MCP client such as Claude Code or Claude Desktop:
./run.sh verifies the extracted reference files, runs the deterministic engine (app/engine.js) and
runs the independent Python recompute. This server only runs that script and reads its results.

Read-only by design:
  - No tool writes to source/, reference/, outputs/ or any other project file.
  - Each run_review call writes run.sh output to a fresh temporary folder outside the project.
  - There is no tool to sign off reference lines (R1) or approve findings (R2). People do that in
    app/billing-review.html (Review tab) and save the downloaded files into reference/.

Protocol: newline-delimited JSON-RPC 2.0 on stdin/stdout. Logs go to stderr only.
Run:      python3 -I mcp/billing_review_server.py   (any cwd; the project root comes from this file)
Needs:    Python 3.8+ standard library; run.sh needs node or macOS jsc.
"""
import atexit
import csv
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_SH = ROOT / "run.sh"
SERVER_INFO = {"name": "billing-review", "version": "1.0.0"}
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
RUN_TIMEOUT_S = 600

# The files the engine reads (app/cli.js): 12 exports, plus 3 reference files kept in reference_dir.
EXPORT_CSVS = (
    "contract_register.csv", "netsuite_gl_detail.csv", "netsuite_opening_balances.csv",
    "netsuite_revenue_plan_detail.csv", "product_account_mapping.csv", "product_usage.csv",
    "salesforce_accounts.csv", "stripe_credit_note_lines.csv", "stripe_credit_notes.csv",
    "stripe_invoice_lines.csv", "stripe_invoices.csv", "usage_batch_controls.csv",
)
REFERENCE_CSVS = ("contract_terms.csv", "approvals.csv", "decisions.csv")
SERVABLE = EXPORT_CSVS + REFERENCE_CSVS
CLASSES = ("Error", "Open", "Explained")
STATUSES = ("PASS", "WARN", "FAIL")

READ_ONLY = ("Read-only: it never writes to source/, reference/, outputs/ or any project file, "
             "and it cannot sign off reference lines (R1) or approve findings (R2).")
NO_WRITE_TOOLS = ("This server has no tool to approve or reject findings, sign off reference lines, "
                  "edit files, post to Slack, or issue invoices or JEs. People do sign-off (R1) and "
                  "approval (R2) in app/billing-review.html (Review tab) and save the downloaded files into reference/.")
INSTRUCTIONS = ("Read-only access to the RelayCloud month-end billing review (contract <-> metering <-> Stripe <-> NetSuite). "
                "Call run_review first (defaults: exports_dir 'source', reference_dir 'reference'); other tools run it "
                "automatically if nothing is cached. Money is USD with 2 decimals. Every finding cites file:line evidence; "
                "get_source_row opens the cited CSV row. " + NO_WRITE_TOOLS)

_OUT = sys.stdout.buffer
sys.stdout = sys.stderr          # a stray print() can never corrupt the JSON-RPC stream
STATE = {"run": None}


class ToolError(Exception):
    """A refusal or failure reported to the client as a tool result with isError: true."""


def log(*parts):
    print("[billing-review]", *parts, file=sys.stderr, flush=True)


def usd(cents):
    """Integer cents -> '$1,234.56' (integer arithmetic, no float rounding)."""
    if cents is None:
        return None
    c = int(cents)
    d, r = divmod(abs(c), 100)
    return "{}${:,}.{:02d}".format("-" if c < 0 else "", d, r)


def inside_root(p):
    return p == ROOT or ROOT in p.parents


def rel(p):
    return "." if p == ROOT else str(p.relative_to(ROOT))


def project_dir(value, arg, default):
    """Resolve a folder argument and refuse anything outside the project root (symlinks resolved)."""
    if value is None:
        value = default
    if not isinstance(value, str) or not value.strip():
        raise ToolError('{} must be a folder path inside the project, for example "{}".'.format(arg, default))
    p = Path(value.strip())
    p = (p if p.is_absolute() else ROOT / p).resolve()
    if not inside_root(p):
        raise ToolError('Refused: {} "{}" resolves to {}, which is outside the project folder {}. '
                        "This server only reviews folders inside the project.".format(arg, value, p, ROOT))
    if not p.is_dir():
        raise ToolError('Refused: {} "{}" is not a folder in the project ({}).'.format(arg, value, p))
    return p


def choice(value, allowed, arg):
    if value is None:
        return None
    if isinstance(value, str):
        for a in allowed:
            if value.strip().lower() == a.lower():
                return a
    raise ToolError("{} must be one of: {}.".format(arg, ", ".join(allowed)))


def sha256(p):
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return None


def csv_rows(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def folder_of(run, name):
    return run["reference_abs"] if name in REFERENCE_CSVS else run["exports_abs"]


# ---------------------------------------------------------------- the pipeline (run.sh) and the cache
def run_pipeline(exports_dir=None, reference_dir=None):
    exp = project_dir(exports_dir, "exports_dir", "source")
    ref = project_dir(reference_dir, "reference_dir", "reference")
    if not (ref / "run_config.json").is_file():
        raise ToolError("Refused: {}/run_config.json is missing. reference_dir must hold run_config.json, "
                        "contract_terms.csv and approvals.csv.".format(rel(ref)))
    prev = STATE["run"]
    kept = ("Cached results are unchanged: still the run on exports_dir={}, reference_dir={}.".format(
        prev["exports_dir"], prev["reference_dir"]) if prev else "No results are cached.")
    out = Path(tempfile.mkdtemp(prefix="billing-review-run-"))
    env = dict(os.environ)  # run.sh calls python3: use this interpreter first (Claude Desktop has a short PATH)
    env["PATH"] = os.pathsep.join([os.path.dirname(sys.executable), env.get("PATH") or "/usr/bin:/bin"])
    cmd = ["/bin/sh", str(RUN_SH), rel(exp), rel(ref), str(out)]
    log("running:", " ".join(cmd))
    try:
        p = subprocess.run(cmd, cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=RUN_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        shutil.rmtree(out, ignore_errors=True)
        raise ToolError("run.sh did not finish within {} seconds. {}".format(RUN_TIMEOUT_S, kept))
    output = p.stdout.decode("utf-8", "replace").strip()
    # run.sh exit codes: 0 ready; 3 ran to the end but NOT READY (results written, shown with the failing checks);
    # 1 a gate stopped the run; 2 no JavaScript runtime.
    if p.returncode not in (0, 3):
        shutil.rmtree(out, ignore_errors=True)
        raise ToolError("run.sh stopped at a gate (exit code {}). The review is not usable until the cause is fixed. "
                        "{}\n\nrun.sh output:\n{}".format(p.returncode, kept, output[-6000:]))
    try:
        results = json.loads((out / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        shutil.rmtree(out, ignore_errors=True)
        raise ToolError("run.sh finished but results.json could not be read ({}). {}\n\nrun.sh output:\n{}".format(
            e, kept, output[-6000:]))
    run = {
        "exports_dir": rel(exp), "reference_dir": rel(ref), "exports_abs": exp, "reference_abs": ref,
        "out_dir": out, "results": results, "log": output,
        "hashes": {n: sha256(folder_of({"exports_abs": exp, "reference_abs": ref}, n) / n) for n in SERVABLE},
        "r1": r1_counts(ref),
    }
    if prev:
        shutil.rmtree(prev["out_dir"], ignore_errors=True)
    STATE["run"] = run
    return run


def ensure_run():
    if STATE["run"]:
        return STATE["run"], False
    return run_pipeline(), True


def cleanup():
    if STATE["run"]:
        shutil.rmtree(STATE["run"]["out_dir"], ignore_errors=True)


def r1_counts(ref):
    out = {}
    for name, label in (("contract_terms.csv", "term_lines"), ("approvals.csv", "message_rows")):
        rows = csv_rows(ref / name)
        done = sum(1 for r in rows if (r.get("reviewed_by") or "").strip())
        out[label] = {"file": name, "total": len(rows), "reviewed": done, "not_reviewed": len(rows) - done}
    return out


def header(run, auto):
    s = run["results"].get("summary", {})
    h = {"exports_dir": run["exports_dir"], "reference_dir": run["reference_dir"], "period": s.get("period"),
         "cutoff": s.get("cutoff"), "ready": s.get("ready"), "results_folder": str(run["out_dir"])}
    if auto:
        h["note"] = "Nothing was cached, so the default review (source + reference) ran first."
    return h


# ---------------------------------------------------------------- views (cents -> USD, evidence -> file:line)
def ref_of(e):
    return "{}:{}".format(e.get("file"), e["line"]) if e.get("line") else str(e.get("file"))


def evidence(items):
    return [{"ref": ref_of(e), "key": e.get("key"), "detail": e.get("detail")} for e in items or []]


def check_view(c):
    v = {"id": c.get("id"), "group": c.get("group"), "name": c.get("name"), "status": c.get("status"), "detail": c.get("detail")}
    if c.get("evidence"):
        v["evidence"] = evidence(c["evidence"])
    return v


def finding_view(f):
    rv = f.get("review") or {}
    v = {
        "id": f.get("id"), "class": f.get("class"), "customer": f.get("customer"),
        "netsuite_id": f.get("ns") or None, "salesforce_id": f.get("sf") or None,
        "component": f.get("component"), "period": f.get("period"), "title": f.get("title"),
        "why": [dict({"test": w.get("test"), "text": w.get("text")},
                     **({"evidence": evidence(w["evidence"])} if w.get("evidence") else {})) for w in f.get("why") or []],
        "calculation": f.get("calc"),
        "billing_correction": usd(f.get("billingCorrection") or 0),
        "revenue_adjustments": {acct: usd(c) for acct, c in (f.get("revenueAdj") or {}).items()},
        "reclass_1160": usd(f.get("reclass") or 0),
        "evidence": evidence(f.get("evidence")),
        "proposed_jes": [{
            "period": j.get("period"), "memo": j.get("memo"), "calculation": j.get("calc"), "status": j.get("status"),
            "lines": [{"account": l.get("account"), "debit": usd(l["debit"]) if l.get("debit") else "",
                       "credit": usd(l["credit"]) if l.get("credit") else ""} for l in j.get("lines") or []],
        } for j in f.get("jes") or []],
        "proposed_billing_documents": [{
            "type": b.get("type"), "customer": b.get("customer"), "stripe_customer": b.get("stripe"),
            "linked_invoice": b.get("linked"), "service_period": b.get("service"), "issue": b.get("issue"),
            "amount": usd(abs(b.get("amount") or 0)), "basis": b.get("detail"),
            "booking_when_issued": b.get("booking"), "status": b.get("status"),
        } for b in f.get("billingDocs") or []],
        "actions": f.get("actions") or [],
        "review": {
            "state": rv.get("state"), "reason": rv.get("reason") or None, "decision": rv.get("decision"),
            "approver": rv.get("approver") or None, "decided_at": rv.get("decided_at") or None, "note": rv.get("note") or None,
            "reference_lines": rv.get("terms"),
            "relies_on": [{"ref": "{}:{}".format(x.get("file"), x.get("line")), "key": x.get("key"),
                           "reviewed_by": x.get("reviewed_by") or None} for x in rv.get("relies") or []],
            "decision_key": rv.get("key"),
        },
    }
    if f.get("exposure"):
        lo, hi = f["exposure"]
        v["conditional_exposure"] = {"low": usd(lo), "high": usd(hi), "booked": False}
    return v


# ---------------------------------------------------------------- tools
def tool_run_review(args):
    run = run_pipeline(args.get("exports_dir"), args.get("reference_dir"))
    r = run["results"]
    s, acc = r["summary"], r.get("config", {}).get("accounts", {})
    u, p, ca = acc.get("usageRev", "4010"), acc.get("platformRev", "4000"), acc.get("contractAsset", "1160")
    non_pass = [check_view(c) for c in r["checks"] if c.get("status") != "PASS"]
    fails = sum(1 for c in non_pass if c["status"] == "FAIL")
    lo, hi = s.get("exposure") or [0, 0]
    return {
        "review_of": header(run, False),
        "readiness": "Ready: no check failed." if s.get("ready") else
                     "NOT READY: {} check(s) failed. Do not present the findings as final.".format(fails),
        "pipeline_log": run["log"].splitlines(),
        "finding_counts": s.get("counts"),
        "service_month": s.get("month"),
        "underbilled": usd(s.get("underbilled")),
        "overbilled": usd(s.get("overbilled")),
        "revenue_changes": {
            "{} usage revenue".format(u): usd(s.get("usageRevAdj")),
            "{} platform revenue".format(p): usd(s.get("platformRevAdj")),
            "net revenue change": usd((s.get("usageRevAdj") or 0) + (s.get("platformRevAdj") or 0)),
            "{} incremental reclass".format(ca): usd(s.get("reclassAdj")),
        },
        "bridges": {
            u: {"gl_posted": usd(s.get("gl4010")), "expected_after_corrections": usd(s.get("exp4010"))},
            p: {"gl_posted": usd(s.get("gl4000")), "expected_after_corrections": usd(s.get("exp4000"))},
        },
        "conditional_exposure": {"low": usd(lo), "high": usd(hi),
                                 "note": "Not booked. Open items only; kept apart from underbilled and overbilled."},
        "review_status": dict(s.get("review") or {}, meaning=(
            "R2 states of the findings that need action (Error and Open). 'provisional' counts findings of any class "
            "that rest on reference lines nobody has signed off yet (R1).")),
        "non_pass_checks": non_pass,
        "followups": [{"customer": x.get("customer"), "period": x.get("period"), "text": x.get("text")} for x in r.get("followups") or []],
        "read_only": "Nothing was posted, issued, signed off or approved. All JEs and billing documents are proposals. " + NO_WRITE_TOOLS,
    }


def tool_list_findings(args):
    cls = choice(args.get("class"), CLASSES, "class")
    run, auto = ensure_run()
    fs = [f for f in run["results"]["findings"] if cls is None or f.get("class") == cls]
    return {"review_of": header(run, auto), "class": cls or "all", "count": len(fs),
            "findings": [{"id": f.get("id"), "class": f.get("class"), "customer": f.get("customer"),
                          "component": f.get("component"), "title": f.get("title"),
                          "review_state": (f.get("review") or {}).get("state")} for f in fs]}


def tool_get_finding(args):
    fid = args.get("id")
    if not isinstance(fid, str) or not fid.strip():
        raise ToolError('id is required, for example "F-01". Call list_findings to see the ids.')
    run, auto = ensure_run()
    fs = run["results"]["findings"]
    want = fid.strip().upper().replace(" ", "")
    m = re.fullmatch(r"F-?(\d+)", want)
    if m:
        want = "F-{:02d}".format(int(m.group(1)))
    for f in fs:
        if f.get("id") == want:
            return {"review_of": header(run, auto), "finding": finding_view(f)}
    raise ToolError('No finding "{}" in this run. Ids: {}.'.format(fid, ", ".join(f.get("id") for f in fs)))


def tool_list_checks(args):
    status = choice(args.get("status"), STATUSES, "status")
    run, auto = ensure_run()
    cs = run["results"]["checks"]
    counts = {st: sum(1 for c in cs if c.get("status") == st) for st in STATUSES}
    sel = [check_view(c) for c in cs if status is None or c.get("status") == status]
    return {"review_of": header(run, auto), "counts": counts, "status": status or "all", "count": len(sel), "checks": sel}


def tool_get_source_row(args):
    name, line = args.get("file"), args.get("line")
    if not isinstance(name, str) or not name.strip():
        raise ToolError('file is required: a CSV name such as "stripe_invoice_lines.csv".')
    name = name.strip()
    if name not in SERVABLE:
        what = "a path; give a bare file name" if any(ch in name for ch in "/\\") or ".." in name else "not a file the review reads"
        raise ToolError('Refused: "{}" is {}. get_source_row serves only these CSVs from the last run\'s folders: {}.'.format(
            name, what, ", ".join(SERVABLE)))
    if isinstance(line, str) and line.strip().isdigit():
        line = int(line.strip())
    if isinstance(line, bool) or not isinstance(line, int):
        raise ToolError("line must be a whole number: the 1-based CSV line the engine cites "
                        "(line 1 is the header; line 2 is the first data row).")
    if line < 2:
        raise ToolError("Refused: line {}. Line 1 is the header; data rows start at line 2.".format(line))
    run, auto = ensure_run()
    folder = folder_of(run, name)
    path = (folder / name).resolve()
    if not inside_root(path):
        raise ToolError("Refused: {}/{} resolves outside the project folder ({}).".format(rel(folder), name, path))
    if not path.is_file():
        extra = " decisions.csv is optional: it exists only after the Controller records decisions." if name == "decisions.csv" else ""
        raise ToolError("{}/{} does not exist.{}".format(rel(folder), name, extra))
    hdr, rec, last = None, None, 1
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rd = csv.reader(fh)            # one CSV record per line number, as the engine counts them
        hdr = next(rd, None)
        for n, r in enumerate(rd, start=2):
            last = n
            if n == line:
                rec = r
                break
    if hdr is None:
        raise ToolError("{}/{} is empty.".format(rel(folder), name))
    if rec is None:
        raise ToolError("{}/{} has no line {}; its last line is {}.".format(rel(folder), name, line, last))
    if not rec:
        raise ToolError("{}/{} line {} is blank.".format(rel(folder), name, line))
    out = {"review_of": header(run, auto), "file": name, "folder": rel(folder), "line": line,
           "row": {h: (rec[i] if i < len(rec) else "") for i, h in enumerate(hdr)}}
    if len(rec) > len(hdr):
        out["extra_fields"] = rec[len(hdr):]
    r = run["results"]
    cited = []
    for f in r.get("findings") or []:
        items = list(f.get("evidence") or []) + [e for w in f.get("why") or [] for e in w.get("evidence") or []]
        if any(e.get("file") == name and e.get("line") == line for e in items):
            cited.append(f.get("id"))
    for c in r.get("checks") or []:
        if any(e.get("file") == name and e.get("line") == line for e in c.get("evidence") or []):
            cited.append(c.get("id"))
    out["cited_by"] = sorted(set(cited))
    if sha256(path) != run["hashes"].get(name):
        out["warning"] = "This file changed after the run. Line numbers may no longer match the findings. Call run_review again."
    return out


def tool_get_review_status(args):
    run, auto = ensure_run()
    r = run["results"]
    s = r["summary"]
    by_id = {c.get("id"): c for c in r["checks"] if c.get("group") == "Review"}
    need = [f for f in r["findings"] if f.get("class") != "Explained"]
    rows = []
    for f in need:
        rv = f.get("review") or {}
        rows.append({
            "id": f.get("id"), "class": f.get("class"), "customer": f.get("customer"), "component": f.get("component"),
            "title": f.get("title"), "state": rv.get("state"), "reason": rv.get("reason") or None,
            "reference_lines": rv.get("terms"),
            "unreviewed_reference_lines": ["{}:{} {}".format(x.get("file"), x.get("line"), x.get("key"))
                                           for x in rv.get("relies") or [] if not x.get("reviewed_by")],
            "approver": rv.get("approver") or None, "decided_at": rv.get("decided_at") or None,
        })
    return {
        "review_of": header(run, auto),
        "R1_reference_signoff": dict(run["r1"], check=check_view(by_id["C11"]) if "C11" in by_id else None,
                                     rule="A finding that rests on an unreviewed line is Provisional and cannot be approved."),
        "R2_controller_decisions": {"counts": s.get("review"),
                                    "checks": [check_view(by_id[k]) for k in ("C19", "C20", "C21") if k in by_id],
                                    "rule": "An approval counts only if every line behind the finding is reviewed, the approver "
                                            "did not review those lines, and the amounts still match."},
        "findings_needing_action": rows,
        "how_people_sign_off": NO_WRITE_TOOLS + " Then call run_review again.",
    }


def _schema(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


TOOLS = [
    {"name": "run_review",
     "description": ("Run the full billing review with ./run.sh: (1) verify the extracted reference files against the contract text, "
                     "(2) run the deterministic engine (contract <-> metering <-> Stripe <-> NetSuite), (3) independent Python "
                     "recompute. If a gate stops the run, returns isError with run.sh's message. On success, caches the results "
                     "for the other tools and returns readiness, finding counts, underbilled/overbilled, revenue changes, "
                     "conditional exposure, review status and every check that is not PASS. run.sh output goes to a fresh "
                     "temporary folder, never to outputs/. " + READ_ONLY),
     "inputSchema": _schema({
         "exports_dir": {"type": "string", "default": "source",
                         "description": "Folder of the 12 export CSVs, inside the project. 'source' is October 2026; 'break_test' has 5 injected faults."},
         "reference_dir": {"type": "string", "default": "reference",
                           "description": "Folder with run_config.json, contract_terms.csv, approvals.csv (and optional decisions.csv), inside the project."}})},
    {"name": "list_findings",
     "description": "List the findings of the cached review: id, class, customer, component, title and review state. " + READ_ONLY,
     "inputSchema": _schema({"class": {"type": "string", "enum": list(CLASSES), "description": "Only this class. Omit for all."}})},
    {"name": "get_finding",
     "description": ("One finding in full: why the four sources disagree (tests), the calculation, evidence as file:line, proposed "
                     "October JEs, proposed billing documents (November issue date), actions, and review state and reason. " + READ_ONLY),
     "inputSchema": _schema({"id": {"type": "string", "description": "Finding id, for example F-01."}}, ["id"])},
    {"name": "list_checks",
     "description": "The run's control checks (completeness, usage, identity, contracts, review gates) with status and detail. " + READ_ONLY,
     "inputSchema": _schema({"status": {"type": "string", "enum": list(STATUSES), "description": "Only this status. Omit for all."}})},
    {"name": "get_source_row",
     "description": ("Open one cited CSV row as header -> value, from the folders of the last run. Serves only the 12 export CSVs plus "
                     "contract_terms.csv, approvals.csv and decisions.csv. line is the 1-based CSV line the engine cites "
                     "(line 2 = first data row). " + READ_ONLY),
     "inputSchema": _schema({"file": {"type": "string", "enum": list(SERVABLE), "description": "Bare CSV file name."},
                             "line": {"type": "integer", "minimum": 2, "description": "CSV line number as cited, e.g. 86."}},
                            ["file", "line"])},
    {"name": "get_review_status",
     "description": ("Human review state: R1 (reference lines signed off) and R2 (Controller decisions) counts, and for each finding "
                     "that needs action its review state and the unreviewed reference lines behind it. Shows status only. " + READ_ONLY),
     "inputSchema": _schema({})},
]
for _t in TOOLS:
    _t["annotations"] = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
HANDLERS = {"run_review": tool_run_review, "list_findings": tool_list_findings, "get_finding": tool_get_finding,
            "list_checks": tool_list_checks, "get_source_row": tool_get_source_row, "get_review_status": tool_get_review_status}
ARG_NAMES = {t["name"]: set(t["inputSchema"]["properties"]) for t in TOOLS}


# ---------------------------------------------------------------- JSON-RPC / MCP plumbing
def text_result(text, is_error):
    return {"content": [{"type": "text", "text": text}], "isError": bool(is_error)}


def call_tool(params):
    name, args = params.get("name"), params.get("arguments")
    args = {} if args is None else args
    if name not in HANDLERS:
        return text_result('Unknown tool "{}". Tools: {}. {}'.format(name, ", ".join(HANDLERS), NO_WRITE_TOOLS), True)
    if not isinstance(args, dict):
        return text_result("arguments must be a JSON object.", True)
    extra = sorted(set(args) - ARG_NAMES[name])
    if extra:
        return text_result("Unknown argument(s) for {}: {}. Allowed: {}.".format(
            name, ", ".join(extra), ", ".join(sorted(ARG_NAMES[name])) or "none"), True)
    try:
        return text_result(json.dumps(HANDLERS[name](args), indent=2, ensure_ascii=False), False)
    except ToolError as e:
        return text_result(str(e), True)
    except Exception as e:  # report, do not crash the server
        log(traceback.format_exc())
        return text_result("Internal error in {}: {}. Details are in the server log (stderr).".format(name, e), True)


def rpc_error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def handle(msg):
    if not isinstance(msg, dict):
        return rpc_error(None, -32600, "Invalid Request: expected a JSON object.")
    if "method" not in msg:
        return None                      # a response from the client; this server sends no requests
    if "id" not in msg:
        return None                      # notification (e.g. notifications/initialized): no reply
    mid, method, params = msg["id"], msg["method"], msg.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion") if isinstance(params, dict) else None
        result = {"protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                  "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return rpc_error(mid, -32602, "Invalid params: tools/call needs params.name.")
        result = call_tool(params)
    else:
        return rpc_error(mid, -32601, "Method not found: {}".format(method))
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def safe_handle(msg):
    try:
        return handle(msg)
    except Exception as e:
        log(traceback.format_exc())
        mid = msg.get("id") if isinstance(msg, dict) else None
        return None if isinstance(msg, dict) and "id" not in msg else rpc_error(mid, -32603, "Internal error: {}".format(e))


def send(obj):
    _OUT.write((json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    _OUT.flush()


def main():
    atexit.register(cleanup)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    log("ready; project root", ROOT)
    for raw in iter(sys.stdin.buffer.readline, b""):
        if not raw.strip():
            continue
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            send(rpc_error(None, -32700, "Parse error: each line must be one JSON-RPC message."))
            continue
        if isinstance(msg, list):        # JSON-RPC batch (older protocol versions)
            replies = [x for x in (safe_handle(m) for m in msg) if x is not None]
            if not msg:
                replies = [rpc_error(None, -32600, "Invalid Request: empty batch.")]
            if replies:
                send(replies)
            continue
        reply = safe_handle(msg)
        if reply is not None:
            send(reply)
    log("stdin closed; exiting")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
