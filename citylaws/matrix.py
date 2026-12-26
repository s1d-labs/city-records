"""Pivot out/hits.csv into a city x type count table (out/matrix.md). Cell: archive docs / scrape_hub docs / gazette items."""
import csv
from collections import defaultdict

types = list(csv.DictReader(open("doctypes.csv")))
cities = ["bengaluru", "delhi", "chennai", "pune", "chandigarh", "thiruvananthapuram"]
n = defaultdict(int)
for r in csv.DictReader(open("out/hits.csv")):
    n[(r["city"], r["type_id"], r["source"])] += int(r["docs"] or 0)

with open("out/matrix.md", "w") as f:
    f.write("| Type | " + " | ".join(c.title() for c in cities) + " |\n|---|" + "---|" * len(cities) + "\n")
    for t in types:
        cells = [" / ".join(str(n[(c, t["type_id"], s)]) for s in ("archive", "scrape_hub", "egazette")) for c in cities]
        f.write(f"| {t['type_id']} {t['type']} | " + " | ".join(cells) + " |\n")
print(open("out/matrix.md").read())

# gap.csv (checked by hand) -> status grid
gap = {(r["city"], r["type_id"]): r["status"] for r in csv.DictReader(open("gap.csv"))}
with open("out/gap_grid.md", "w") as f:
    f.write("| Function | Type | " + " | ".join(c.title() for c in cities) + " |\n|---|---|" + "---|" * len(cities) + "\n")
    for t in types:
        f.write(f"| {t['function'].title()} | {t['type_id']} {t['type']} | " + " | ".join(gap.get((c, t["type_id"]), "") for c in cities) + " |\n")
    f.write("\n| City | H | P | U | S | M |\n|---|---|---|---|---|---|\n")
    for c in cities:
        f.write(f"| {c.title()} | " + " | ".join(str(sum(gap.get((c, t["type_id"])) == s for t in types)) for s in "HPUSM") + " |\n")
print(open("out/gap_grid.md").read())
