"""OCR trial on the hub: first pages of sampled archive documents -> text, time, document types.

Input ocr_sample.tsv (city, sha, url), made on the box. No database use: `archive get/text SHA` read the bucket only.
Output out/ocr_trial.jsonl (one line per document) and a summary on stdout.
Run: a5 run ocrtrial --mem 16G -- nice -n 19 /opt/hub-venv/bin/python ocr_trial.py
Full run: a5 run ocrfull --mem 40G -- env OCR_IN=ocr_full.tsv OCR_OUT=out/ocr_full.jsonl OCR_PAGES=6 OCR_WORKERS=32 OCR_TEXT=1 nice -n 19 /opt/hub-venv/bin/python ocr_trial.py
"""
import csv, json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
import fitz  # PyMuPDF

# Trial defaults; the full run sets OCR_IN=ocr_full.tsv OCR_OUT=out/ocr_full.jsonl OCR_PAGES=6 OCR_WORKERS=32 OCR_TEXT=1
PAGES, DPI, WORKERS = int(os.environ.get("OCR_PAGES", 3)), 200, int(os.environ.get("OCR_WORKERS", 16))
IN, OUT, KEEP_TEXT = os.environ.get("OCR_IN", "ocr_sample.tsv"), os.environ.get("OCR_OUT", "out/ocr_trial.jsonl"), os.environ.get("OCR_TEXT") == "1"
LANG = {"delhi": "eng+hin", "chandigarh": "eng+hin", "chennai": "eng+tam", "pune": "eng+mar",
        "bengaluru": "eng+kan", "karnataka-dpal": "eng+kan", "thiruvananthapuram": "eng+mal"}
TYPES = {t["type_id"]: re.compile("|".join(re.escape(p) for p in re.findall(r'"([^"]+)"', t["query"])), re.I)
         for t in csv.DictReader(open("doctypes.csv"))}

def readable(s):
    """Share of non-space characters that are ASCII letters/digits or Indic script (U+0900-U+0DFF); legacy-font text scores low."""
    s = re.sub(r"\s", "", s)
    if not s:
        return 0.0
    return round(sum(c.isascii() and c.isalnum() or "ऀ" <= c <= "෿" for c in s) / len(s), 3)

def run(row):
    city, sha, url = row
    out = {"city": city, "sha": sha, "url": url}
    old = subprocess.run(["archive", "text", sha], capture_output=True, text=True).stdout
    out.update(old_chars=len(old.strip()), old_readable=readable(old))
    t0 = time.time()
    with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
        f = os.path.join(d, "doc")
        g = subprocess.run(["archive", "get", sha, "-o", f], capture_output=True, text=True)
        if g.returncode:
            return {**out, "err": g.stderr.strip()[:200]}
        try:
            doc = fitz.open(f)
            out["pages_total"] = doc.page_count
            imgs = []
            for i in range(min(PAGES, doc.page_count)):
                p = os.path.join(d, f"p{i}.png")
                doc[i].get_pixmap(dpi=DPI).save(p)
                imgs.append(p)
        except Exception as e:  # not a readable PDF or image
            return {**out, "err": f"open: {e}"[:200]}
        text = ""
        for p in imgs:
            r = subprocess.run(["tesseract", p, "-", "-l", LANG[city]], capture_output=True, text=True,
                               env={**os.environ, "OMP_THREAD_LIMIT": "1"})
            text += r.stdout
    out.update(pages_done=len(imgs), secs=round(time.time() - t0, 1), chars=len(text.strip()),
               readable=readable(text), **({"text": text} if KEEP_TEXT else {}), types=[k for k, rx in TYPES.items() if rx.search(text)],
               old_types=[k for k, rx in TYPES.items() if rx.search(old)], head=re.sub(r"\s+", " ", text)[:200])
    return out

if __name__ == "__main__":
    assert readable("Budget 2024") == 1.0 and readable("¸ÀPÁðgÀ") < 0.3 and readable("ಬಜೆಟ್") == 1.0
    rows = [r for r in csv.reader(open(IN), delimiter="\t")][1:]
    os.makedirs("out", exist_ok=True)
    done = {json.loads(l)["sha"] for l in open(OUT)} if os.path.exists(OUT) else set()  # resume after a stop
    rows = [r for r in rows if r[1] not in done]
    print(f"{len(done)} done before, {len(rows)} to do, {PAGES} pages, {WORKERS} workers", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(WORKERS) as ex, open(OUT, "a") as f:
        res = []
        for r in ex.map(run, rows, chunksize=4):
            f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush(); res.append(r)
    print(f"{len(res)} docs in {time.time() - t0:.0f}s with {WORKERS} workers")
    for city in sorted({r["city"] for r in res}):
        rs = [r for r in res if r["city"] == city]
        ok = [r for r in rs if "err" not in r]
        pages = sum(r["pages_done"] for r in ok)
        print(city, f"docs {len(rs)} ok {len(ok)} pages {pages}",
              f"sec/page {sum(r['secs'] for r in ok) / max(pages, 1):.1f}",
              f"with text {sum(r['chars'] > 200 for r in ok)}",
              f"readable {sum(r['readable'] for r in ok) / max(len(ok), 1):.2f} (before {sum(r['old_readable'] for r in ok) / max(len(ok), 1):.2f})",
              f"typed {sum(bool(r['types']) for r in ok)} (before {sum(bool(r['old_types']) for r in ok)})", flush=True)
    sys.exit(0)
