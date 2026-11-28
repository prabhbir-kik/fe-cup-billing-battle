"""Smoke test for the read-only MCP server (mcp/billing_review_server.py).

Spawns the server over stdio from an unrelated working folder, speaks newline-delimited JSON-RPC 2.0 to it,
checks the October answers and the refusals, and proves that no project file changed (sha256 of every
file in the project, outputs/ and reference/ included, before and after).
Usage: python3 -I work/scripts/mcp_smoke_test.py        Exit code 0 = every check passed.
"""
import csv, hashlib, json, os, queue, subprocess, sys, tempfile, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "mcp" / "billing_review_server.py"
SIX = {"run_review", "list_findings", "get_finding", "list_checks", "get_source_row", "get_review_status"}
EXPORTS = ROOT / "source"
REFERENCE = ROOT / "reference"
REF_FILES = {"contract_terms.csv", "approvals.csv", "decisions.csv"}

results = []
def expect(name, ok, detail=""):
    results.append(bool(ok)); print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""), flush=True)

def tree_hashes():
    out = {}
    for d, dirs, files in os.walk(ROOT):
        if Path(d) == ROOT:      # skip git metadata and other git worktrees (other sessions may be writing there)
            dirs[:] = [x for x in dirs if x != ".git"]; files = [x for x in files if x != ".git"]
        if Path(d) == ROOT / ".claude":
            dirs[:] = [x for x in dirs if x != "worktrees"]
        for f in files:
            p = Path(d) / f
            out[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out

class Server:
    def __init__(self):
        self.err = tempfile.TemporaryFile()
        self.p = subprocess.Popen([sys.executable, "-I", str(SERVER)], cwd="/", stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.err)
        self.q, self.n = queue.Queue(), 0
        threading.Thread(target=self._read, daemon=True).start()
    def _read(self):
        for line in iter(self.p.stdout.readline, b""): self.q.put(line)
        self.q.put(None)
    def send(self, obj):
        self.p.stdin.write((json.dumps(obj) + "\n").encode()); self.p.stdin.flush()
    def recv(self, timeout=300):
        line = self.q.get(timeout=timeout)
        if line is None: raise RuntimeError("server closed stdout")
        return json.loads(line)          # fails if the server wrote anything but one JSON message per line
    def request(self, method, params=None):
        self.n += 1
        self.send(dict({"jsonrpc": "2.0", "id": self.n, "method": method}, **({"params": params} if params is not None else {})))
        msg = self.recv()
        if msg.get("id") != self.n: raise RuntimeError(f"reply id {msg.get('id')} does not match request id {self.n}")
        return msg
    def tool(self, name, args=None):
        res = self.request("tools/call", {"name": name, "arguments": args or {}})["result"]
        text = res["content"][0]["text"]
        try: data = json.loads(text)
        except ValueError: data = None
        return bool(res.get("isError")), text, data
    def stderr(self):
        self.err.seek(0); return self.err.read().decode("utf-8", "replace")

def csv_line(path, line):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    return dict(zip(rows[0], rows[line - 1]))

before = tree_hashes()
srv = Server()
try:
    # ---- protocol
    init = srv.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "smoke-test", "version": "1"}})["result"]
    expect("initialize: protocolVersion 2025-06-18, serverInfo billing-review, tools capability",
           init.get("protocolVersion") == "2025-06-18" and init.get("serverInfo", {}).get("name") == "billing-review"
           and init.get("capabilities") == {"tools": {}}, json.dumps(init)[:300])
    old = srv.request("initialize", {"protocolVersion": "2024-11-05"})["result"]["protocolVersion"]
    unknown = srv.request("initialize", {"protocolVersion": "1999-01-01"})["result"]["protocolVersion"]
    expect("initialize: echoes a supported version (2024-11-05), falls back to 2025-06-18 for an unknown one",
           old == "2024-11-05" and unknown == "2025-06-18", f"{old}, {unknown}")
    srv.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    ping = srv.request("ping")
    expect("notifications/initialized gets no reply; ping -> {}", ping.get("result") == {}, json.dumps(ping))
    tools = srv.request("tools/list")["result"]["tools"]
    names = {t["name"] for t in tools}
    expect("tools/list has exactly the 6 tools", names == SIX, str(sorted(names)))
    expect("every tool says it is read-only and has an object input schema",
           all("Read-only" in t["description"] and t["inputSchema"].get("type") == "object" for t in tools))
    err = srv.request("resources/list").get("error", {})
    expect("unknown method -> JSON-RPC error -32601", err.get("code") == -32601, json.dumps(err))

    # ---- the October review
    bad, text, rr = srv.tool("run_review")
    expect("run_review (defaults) succeeds", not bad and rr, text[:400])
    rr = rr or {}
    expect("run_review: ready, 5 Error findings", rr.get("review_of", {}).get("ready") is True and (rr.get("finding_counts") or {}).get("Error") == 5,
           json.dumps(rr.get("finding_counts")))
    expect("run_review: underbilled $6,835.53 and overbilled $3,096.80",
           rr.get("underbilled") == "$6,835.53" and rr.get("overbilled") == "$3,096.80", f"{rr.get('underbilled')} / {rr.get('overbilled')}")
    folder = Path(rr.get("review_of", {}).get("results_folder", "/"))
    expect("run_review: run.sh output went to a temporary folder outside the project",
           folder.is_dir() and ROOT not in folder.resolve().parents and (folder / "results.json").is_file(), str(folder))

    bad, text, lf = srv.tool("list_findings", {"class": "Error"})
    jsw = [f for f in (lf or {}).get("findings", []) if f["customer"].startswith("Juniper Signal Works")]
    expect("list_findings(class=Error) lists 5 findings, one for Juniper Signal Works",
           not bad and lf["count"] == 5 and len(jsw) == 1, text[:300])
    bad, text, gf = srv.tool("get_finding", {"id": jsw[0]["id"] if jsw else "F-01"})
    fin = (gf or {}).get("finding", {})
    docs = fin.get("proposed_billing_documents", [])
    expect("get_finding(Juniper): billing correction $3,135.22 (supplemental invoice)",
           not bad and fin.get("billing_correction") == "$3,135.22" and any(d["amount"] == "$3,135.22" for d in docs), text[:400])

    cited = [e for e in fin.get("evidence", []) + [x for w in fin.get("why", []) for x in w.get("evidence", [])] if ":" in e["ref"]]
    ok_rows = []
    for e in cited:
        name, line = e["ref"].rsplit(":", 1)
        bad, text, row = srv.tool("get_source_row", {"file": name, "line": int(line)})
        truth = csv_line((REFERENCE if name in REF_FILES else EXPORTS) / name, int(line))
        ok_rows.append(not bad and row["row"] == truth and jsw[0]["id"] in row["cited_by"])
    expect(f"get_source_row returns the real CSV row for each of the {len(cited)} file:line citations in that finding",
           cited and all(ok_rows), str(ok_rows))

    # ---- refusals (path safety, unknown names, no write tools)
    bad, text, _ = srv.tool("run_review", {"exports_dir": "../.."})
    expect('run_review(exports_dir="../..") is refused (outside the project)', bad and "outside the project" in text, text[:300])
    bad, text, _ = srv.tool("run_review", {"reference_dir": "/etc"})
    expect('run_review(reference_dir="/etc") is refused', bad and "outside the project" in text, text[:300])
    bad, text, _ = srv.tool("get_source_row", {"file": "secrets.csv", "line": 2})
    expect("get_source_row with an unknown file name is refused", bad and "Refused" in text, text[:300])
    bad, text, _ = srv.tool("get_source_row", {"file": "../../../etc/passwd", "line": 2})
    expect("get_source_row with a path is refused", bad and "Refused" in text, text[:300])
    bad, text, _ = srv.tool("get_source_row", {"file": "product_usage.csv", "line": 1})
    expect("get_source_row line 1 (header) is refused", bad, text[:300])
    bad, text, _ = srv.tool("approve_finding", {"id": "F-01"})
    expect("unknown tool (approve_finding) -> isError, and the server says it has no approval tool",
           bad and "no tool to approve" in text, text[:300])
    bad, text, lf = srv.tool("list_findings")
    expect("cached review is intact after the refusals (13 findings, exports_dir source)",
           not bad and lf["count"] == 13 and lf["review_of"]["exports_dir"] == "source", text[:300])

    # ---- the other tools
    bad, text, lc = srv.tool("list_checks", {"status": "WARN"})
    expect("list_checks(status=WARN) returns only WARN checks, C11 among them",
           not bad and lc["checks"] and all(c["status"] == "WARN" for c in lc["checks"]) and any(c["id"] == "C11" for c in lc["checks"]), text[:300])
    bad, text, rs = srv.tool("get_review_status")
    need = (rs or {}).get("findings_needing_action", [])
    expect("get_review_status: R1 and R2 counts, 6 findings needing action, each with its unreviewed lines",
           not bad and "R1_reference_signoff" in rs and "R2_controller_decisions" in rs and len(need) == 6
           and all("unreviewed_reference_lines" in x for x in need), text[:300])

    # ---- shutdown
    srv.p.stdin.close()
    code = srv.p.wait(timeout=30)
    expect("server exits cleanly when stdin closes, and removes its temporary results folder",
           code == 0 and not folder.exists(), f"exit {code}, folder exists: {folder.exists()}")
except Exception as e:
    expect(f"smoke test ran to the end", False, f"{type(e).__name__}: {e}")
finally:
    if srv.p.poll() is None: srv.p.kill()

after = tree_hashes()
changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
n_out = sum(1 for k in before if k.startswith("outputs" + os.sep))
n_ref = sum(1 for k in before if k.startswith("reference" + os.sep))
expect(f"no project file changed: {len(before)} files hashed before and after, incl. outputs/ ({n_out}) and reference/ ({n_ref})",
       not changed, ", ".join(changed[:10]))
if not all(results):
    print("\nServer stderr:\n" + srv.stderr()[-4000:])
print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)
