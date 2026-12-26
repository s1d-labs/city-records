"""Fetch the public GBA Naksha data (what the public web page itself loads; no login).
Run through an Indian proxy:  myproxy run python3 scripts/naksha_fetch.py OUTDIR [--progress]
One request at a time, 1 s apart. The progress step is slow (one request per work)."""
import json, os, sys, time, urllib.request

B = "https://gisapi.bbmp.gov.in/gba-naksha-api/api"
H = {"User-Agent": "Mozilla/5.0", "Origin": "https://gba.karnataka.gov.in"}

def get(path):
    time.sleep(1)
    with urllib.request.urlopen(urllib.request.Request(B + path, headers=H), timeout=120) as r:
        return json.load(r)

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for name, path in [("works_list", "/works/list"), ("grants_sanctioned_packages", "/grants/sanctioned/packages"),
                   ("grants_sanctioned_detail", "/grants/sanctioned/detail"), ("grants_overview", "/grants/overview"),
                   ("dashboard_stats", "/dashboard/stats")]:
    json.dump(get(path), open(f"{out}/{name}.json", "w"))
if "--progress" in sys.argv:
    done = set()
    pf = f"{out}/progress.jsonl"
    if os.path.exists(pf):
        done = {json.loads(l)["id"] for l in open(pf)}
    with open(pf, "a") as f:
        for w in json.load(open(f"{out}/works_list.json"))["works"]:
            if w["id"] not in done:
                f.write(json.dumps({"id": w["id"], "updates": get(f"/works/{w['id']}/progress")["updates"]}) + "\n")
                f.flush()
