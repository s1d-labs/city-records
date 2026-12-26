"""Print the numbers used in report-bengaluru-chain.md. Usage: python3 scripts/chain_summary.py TABLESDIR"""
import csv, collections, statistics, sys
d = sys.argv[1]
P = list(csv.DictReader(open(f"{d}/package_tender_link.csv")))
W = list(csv.DictReader(open(f"{d}/naksha_works.csv")))
R = [w for w in W if w["source"] == "RIMS"]
n = lambda rows, k: sum(1 for r in rows if r[k] not in ("", None))
print("packages", len(P), "by grant", dict(collections.Counter(r["grant"] for r in P)))
print("match_class", dict(collections.Counter(r["match_class"] for r in P)))
c = [r for r in P if r["match_class"] == "confident"]
print("confident tender stage", dict(collections.Counter(r["tender_stage"] for r in c)))
x = [float(r["tender_ecv_over_sanction"]) for r in c if r["tender_ecv_over_sanction"]]
print("confident ecv/sanction n", len(x), "in 0.75-0.85", sum(0.75 <= v <= 0.85 for v in x), "median", statistics.median(x))
print("packages with naksha works", sum(int(r["naksha_works"]) > 0 for r in P), "confident+works", sum(int(r["naksha_works"]) > 0 for r in c))
print("packages without works by grant", dict(collections.Counter(r["grant"] for r in P if int(r["naksha_works"]) == 0)))
y = [(float(r["naksha_tender_over_est"]), 0.8 * float(r["kppp_bid_over_ecv"])) for r in c
     if r["tender_stage"] == "Awarded" and r["naksha_tender_over_est"] and r["kppp_bid_over_ecv"]]
print("awarded confident with both ratios", len(y), "within 0.05", sum(abs(a - b) <= 0.05 for a, b in y))
cov = [float(r["naksha_est_lakh"]) / (float(r["sanctioned_estimate_cr"]) * 100) for r in P if int(r["naksha_works"]) > 0]
print("naksha est / sanctioned (packages with works) median", round(statistics.median(cov), 2))
print("works", len(W), "RIMS", len(R), "with job_code", n(W, "job_code"), "RIMS no ward", sum(r["ward_number"] == "" for r in R),
      "RIMS ward range", min(int(r["ward_number"]) for r in R if r["ward_number"]), max(int(r["ward_number"]) for r in R if r["ward_number"]))
print("RIMS no contractor", sum(r["contractor_name"] == "" for r in R), "no tendered_amount", sum(r["tendered_amount"] == "" for r in R))
print("status", dict(collections.Counter(r["status"] for r in W)), "no end date RIMS", sum(r["package_end_date"] == "" for r in R))
pr = [w for w in W if w["progress_updates"] != ""]
print("progress read", len(pr), "updates", sum(int(w["progress_updates"]) for w in pr), "bill_amount filled", sum(int(w["bill_amount_filled"]) for w in pr),
      "approved updates", sum(int(w["approved_updates"]) for w in pr), "works with 0 updates", sum(int(w["progress_updates"]) == 0 for w in pr))
