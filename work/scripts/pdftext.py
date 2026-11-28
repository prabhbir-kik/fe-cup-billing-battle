import sys, pathlib, pypdf
src = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2]); out.mkdir(exist_ok=True)
for p in sorted(src.glob("*.pdf")):
    t = "\n".join(pg.extract_text() for pg in pypdf.PdfReader(p).pages)
    (out / (p.stem + ".txt")).write_text(t)
print("done")
