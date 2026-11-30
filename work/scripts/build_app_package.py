"""Copy one month's exports and reference files into a script the review page can load with one click.

    python3 -I work/scripts/build_app_package.py <exports_dir> <reference_dir> <out_js>

run.sh calls this for October (source/ and reference/ -> app/october-package.js), so the copy always matches
the files the run used. A browser cannot read local folders on its own, which is why the page needs either this
copy or the folder pickers. Each file is copied byte for byte (line endings included); nothing is changed.
The output has no timestamp, so the same inputs always give the same file.
"""
import calendar
import json
import pathlib
import sys

exp, ref, out = (pathlib.Path(a) for a in sys.argv[1:4])
files = {}
for p in sorted(exp.glob("*.csv")) + sorted(ref.glob("*.csv")) + [ref / "run_config.json"]:
    if p.name in files:
        sys.exit(f"{p.name} is in both {exp}/ and {ref}/")
    files[p.name] = p.read_bytes().decode("utf-8")
period = json.loads(files["run_config.json"])["period"]
year, month = (int(x) for x in period.split("-"))
pkg = {"label": f"{calendar.month_name[month]} {year}", "period": period, "exports": exp.as_posix(), "reference": ref.as_posix(), "files": files}
out.write_text("// Built by work/scripts/build_app_package.py from " + exp.as_posix() + "/ and " + ref.as_posix()
               + "/ (run.sh rebuilds it on every October run). Do not edit.\nwindow.BILLING_PACKAGE = "
               + json.dumps(pkg, ensure_ascii=True, indent=0) + ";\n", encoding="ascii")
print(f"{out}: {len(files)} files, {pkg['label']}")
