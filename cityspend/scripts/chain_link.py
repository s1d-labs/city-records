"""Build the Bengaluru chain tables from the Naksha snapshot and the KPPP tenders.
Usage: python3 scripts/chain_link.py RAWDIR OUTDIR PROGRESS.jsonl [MORE.jsonl ...]
Needs one psql connection to scrape_hub (read-only, project kppp-works)."""
import csv, collections, io, json, re, subprocess, sys

raw, out, *progs = sys.argv[1:]
W = json.load(open(f"{raw}/works_list.json"))["works"]
P = json.load(open(f"{raw}/grants_sanctioned_packages.json"))
PR = {}
for pf in progs:
    for l in open(pf):
        r = json.loads(l)
        PR[r["id"]] = r["updates"]

def f(x):
    try: return float(str(x).replace(",", ""))
    except ValueError: return None

def write(name, rows):
    with open(f"{out}/{name}", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

# stage: execution (works) and payment evidence (progress)
wrows = []
for w in W:
    u = PR.get(w["id"])
    wrows.append({k: w.get(k) for k in ["id", "source", "corporation", "zone", "ward_number", "name_of_work", "category", "grant_name",
                  "job_code", "package_num", "estimated_amount", "tendered_amount", "contractor_name", "package_start_date",
                  "package_end_date", "status", "physical_progress_percent", "road_length_meters"]} |
                 {"progress_updates": None if u is None else len(u),
                  "bill_amount_filled": None if u is None else sum(x["bill_amount"] is not None for x in u),
                  "approved_updates": None if u is None else sum(bool(x["is_approved"]) for x in u)})
write("naksha_works.csv", wrows)

agg = collections.defaultdict(lambda: collections.Counter())
for r in wrows:
    a = agg[r["job_code"]]
    a["works"] += 1
    a["est_lakh"] += f(r["estimated_amount"]) or 0
    a["tender_lakh"] += f(r["tendered_amount"]) or 0
    a["with_tender_amount"] += r["tendered_amount"] is not None
    a["with_contractor"] += bool(r["contractor_name"])
    a["completed"] += r["status"] == "Completed"

# tenders (KPPP): BBMP + 5 city corporations
q = r"""select record_id, data->>'org_name' org, data->'details'->'fields'->>'tender_ref_no' ref,
 data->'details'->'fields'->>'stage' stage, data->'details'->'fields'->>'tender_value' ecv,
 data->'details'->'fields'->>'selected_bid_value' bid, data->'details'->'fields'->>'tender_title' title
 from records where project='kppp-works' and (data->>'org_name'='Bruhat Bengaluru Mahanagara Palike'
 or data->>'org_name' ~ '^Bengaluru (West|North|East|South|Central) City Corporation$')"""
txt = subprocess.run(["psql", "-h", "127.0.0.1", "-d", "scrape_hub", "-c", f"\\copy ({q}) to stdout csv header"],
                     capture_output=True, text=True, check=True).stdout
K = list(csv.DictReader(io.StringIO(txt)))
STOP = {"the", "and", "for", "works", "work", "road", "roads", "drain", "drains", "ward", "assembly", "constituency", "improvements",
        "development", "comprehensive", "allied", "other", "package", "providing", "pertaining"}
tok = lambda s: set(re.findall(r"[a-z0-9]{3,}", s.lower())) - STOP
for k in K: k["t"] = tok(k["title"])

prow, use = [], collections.Counter()
for p in P:
    t, best, bj = tok(p["work_name"]), None, 0
    for k in K:
        if t and k["t"]:
            j = len(t & k["t"]) / len(t | k["t"])
            if j > bj: bj, best = j, k
    a = agg.get(p["job_code"], collections.Counter())
    row = {"job_code": p["job_code"], "grant": p["grant"], "corporation": p["corporation"], "parastatal": p["parastatal"],
           "sanctioned_estimate_cr": p["estimated_cr"], "naksha_works": a["works"], "naksha_est_lakh": round(a["est_lakh"], 2),
           "naksha_tender_lakh": round(a["tender_lakh"], 2), "naksha_with_contractor": a["with_contractor"],
           "naksha_completed": a["completed"], "work_name": p["work_name"],
           "tender_ref": best["ref"] if best and bj >= 0.6 else "", "title_similarity": round(bj, 2) if best else 0,
           "tender_org": best["org"] if best and bj >= 0.6 else "", "tender_stage": best["stage"] if best and bj >= 0.6 else "",
           "tender_ecv_over_sanction": "", "kppp_bid_over_ecv": "", "naksha_tender_over_est": ""}
    if row["tender_ref"]:
        use[row["tender_ref"]] += 1
        e = f(best["ecv"]); b = f(best["bid"])
        if e: row["tender_ecv_over_sanction"] = round(e / (p["estimated_cr"] * 1e7), 3)
        if e and b: row["kppp_bid_over_ecv"] = round(b / e, 3)
        if a["est_lakh"] and a["tender_lakh"]: row["naksha_tender_over_est"] = round(a["tender_lakh"] / a["est_lakh"], 3)
    prow.append(row)
for r in prow:
    n = use[r["tender_ref"]] if r["tender_ref"] else 0
    r["tender_shared_by_n_packages"] = n or ""
    # confident = same words (>= 0.8) and no other package claims the tender; ambiguous = the rest above 0.6
    r["match_class"] = "none" if not n else "confident" if r["title_similarity"] >= 0.8 and n == 1 else "ambiguous"
write("package_tender_link.csv", prow)
print(len(W), len(P), len(K), sum(1 for r in prow if r["tender_ref"]))
write("naksha_grants.csv", json.load(open(f"{raw}/grants_sanctioned_detail.json")))
