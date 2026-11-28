"""Make outputs/artifact/: the app as a hosted page (no document wrapper; the host adds one),
with the October package bundled under data/ so it runs on open."""
import pathlib, shutil, sys
root = pathlib.Path(sys.argv[1]); out = root / "outputs" / "artifact"
if out.exists(): shutil.rmtree(out)
(out / "data").mkdir(parents=True)
drop = ('<!doctype html>', '<html lang="en">', '<head>', '<meta charset="utf-8">', '<meta name="viewport"', '</head>', '<body>', '</body>', '</html>')
lines = [l for l in (root / "app" / "billing-review.html").read_text().split("\n") if not l.strip().startswith(drop)]
html = "\n".join(lines)
html = html.replace("<title>RelayCloud Billing Review</title>", '<title>RelayCloud Billing Review</title>\n<meta name="claude:viewport-fit-sides" content="cover">', 1)
html = html.replace('<script src="engine.js"></script>', '<script>window.REVIEW_HOSTED = true;</script>\n<script src="engine.js"></script>', 1)
(out / "billing-review.html").write_text(html)
shutil.copy(root / "app" / "engine.js", out / "engine.js")
for f in (root / "source").glob("*.csv"): shutil.copy(f, out / "data" / f.name)
for f in ["contract_terms.csv", "approvals.csv", "decisions.csv", "run_config.json"]: shutil.copy(root / "reference" / f, out / "data" / f)
print("built", out, len(list((out / "data").iterdir())), "data files")
