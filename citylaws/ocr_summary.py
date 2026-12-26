"""Summarise out/ocr_full.jsonl (75 MB, kept in the bucket) into out/ocr_full_summary.csv for the report.
A file that does not open (error or 0 pages) counts as cut off: no such file in the trial had a PDF end marker."""
import csv, json
from collections import Counter
S = {}
for line in open("out/ocr_full.jsonl"):
    r = json.loads(line)
    c = S.setdefault(r["city"], Counter())
    c["documents"] += 1
    if r.get("err") or not r.get("pages_total"):
        c["cut_off"] += 1
        continue
    c["opened"] += 1
    c["pages"] += r["pages_done"]
    c["text_after_ocr"] += r["chars"] > 200
    c["type_matched"] += bool(r["types"])
cols = ["documents", "cut_off", "opened", "text_after_ocr", "type_matched", "pages"]
assert all(c["cut_off"] + c["opened"] == c["documents"] for c in S.values())
with open("out/ocr_full_summary.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["city"] + cols)
    for city in ["bengaluru", "delhi", "chennai", "pune", "chandigarh", "thiruvananthapuram"]:
        w.writerow([city] + [S[city][k] for k in cols])
print(open("out/ocr_full_summary.csv").read())
