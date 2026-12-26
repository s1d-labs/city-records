"""Print the first words of the top examples per city x type (out/peek.txt), for the check by hand.
archive: `archive text URL`; egazette: the subject; scrape_hub: the file URL. Two workers = at most 2 DB connections."""
import csv, re, subprocess
from concurrent.futures import ThreadPoolExecutor

N = 4
rows = [r for r in csv.DictReader(open("out/hits.csv")) if r["type_id"] != "NOTEXT" and r["examples"]]

def text(url):
    try:
        r = subprocess.run(["archive", "text", url], capture_output=True, text=True, timeout=60)
        return re.sub(r"\s+", " ", r.stdout or "ERR " + (r.stderr.splitlines() or [""])[0])[:220]
    except subprocess.TimeoutExpired:
        return "(timeout)"

ids = [e.split(":")[1].split("(")[0] for r in rows if r["source"] == "egazette" for e in r["examples"].split("\n")[:N]]
subj = {}
if ids:
    q = "select record_id, data->>'subject' from records where project='land-acquisition-egazette' and record_id in (%s)" % ",".join(f"'{i}'" for i in set(ids))
    out = subprocess.run(["psql", "-h", "127.0.0.1", "-d", "scrape_hub", "-X", "-A", "-t", "-F", "\t", "-c", q], capture_output=True, text=True).stdout
    subj = dict(l.split("\t", 1) for l in out.splitlines() if "\t" in l)

urls = sorted({u for r in rows if r["source"] == "archive" for u in r["examples"].split("\n")[:N]})
with ThreadPoolExecutor(2) as ex:
    txt = dict(zip(urls, ex.map(text, urls)))

with open("out/peek.txt", "w") as f:
    for r in rows:
        f.write(f"\n## {r['city']} {r['type_id']} {r['level']} {r['source']} n={r['docs']}\n")
        for e in r["examples"].split("\n")[:N]:
            if r["source"] == "archive":
                f.write(f"- {e}\n    {txt.get(e, '')}\n")
            elif r["source"] == "egazette":
                i = e.split(":")[1].split("(")[0]
                f.write(f"- {e} {subj.get(i, '')[:160]}\n")
            else:
                f.write(f"- {e}\n")
print(len(rows), "cells,", len(urls), "archive texts")
