"""Count lab documents per city x document type. One psql connection at a time.

archive: full-text match on the city's hosts, plus a file-name match (city hosts only); state hosts also need the city words.
Row type NOTEXT: archived documents without text (docs = no text, pages = all docs).
scrape_hub: file-name match (name_re) on city-sites document records.
Output: out/hits.csv (examples: one URL per line inside the field)
"""
import csv, re, subprocess, sys
from collections import defaultdict
from urllib.parse import unquote

def psql(db, sql):
    # ON_ERROR_STOP: a failed or timed-out query must stop the run, never become a silent 0
    r = subprocess.run(["psql", "-h", "127.0.0.1", "-d", db, "-X", "-q", "-A", "-t", "-F", "\t",
                        "-v", "ON_ERROR_STOP=1"], input=sql, capture_output=True, text=True, timeout=3600)
    if r.returncode:
        sys.exit(f"psql failed: {r.stderr}\n{sql}")
    return [l.split("\t") for l in r.stdout.splitlines() if l]

def lit(s):
    return "'" + s.replace("'", "''") + "'"

def norm(url, name):
    return re.sub(r"[_\-%.+/=?&]+", " ", unquote(unquote(f"{url} {name}")).lower())

types = list(csv.DictReader(open("doctypes.csv")))
# self-check of the file-name match: norm() must turn _ - % . into word breaks
rx = {t["type_id"]: re.compile(t["name_re"]) for t in types}
assert rx["G1"].search(norm("https://x.in/DMC_Act_1957.pdf", ""))
assert not rx["G1"].search(norm("https://x.in/contact.pdf", ""))
assert rx["F1"].search(norm("https://x.in/upload/Budget%202024-2025.pdf", ""))
groups = defaultdict(list)  # (city, level, source, city_query) -> names
for r in csv.DictReader(open("cities.csv")):
    groups[(r["city"], r["level"], r["source"], r["city_query"])].append(r["name"])

out = csv.writer(open("out/hits.csv", "w", newline=""))
out.writerow(["city", "level", "source", "type_id", "docs", "pages", "examples"])
for (city, level, source, cq), names in groups.items():
    if source == "egazette":  # Gazette of India subjects; city_query is a regex on the subject
        rows = psql("scrape_hub", f"select record_id, data->>'publish_date', data->>'subject' from records "
                                  f"where project = {lit(names[0])} and data->>'subject' ~* {lit(cq)}")
        for t in types:
            rx = re.compile(t["name_re"])
            hit = [f"egazette:{rid}({d})" for rid, d, s in rows if rx.search(norm("", s))]
            out.writerow([city, level, source, t["type_id"], len(hit), "", "\n".join(hit[:5])])
        print(city, level, source, len(rows), "subjects scanned", flush=True)
        continue
    if source == "scrape_hub":
        rows = []
        for p in names:
            rows += psql("scrape_hub", f"select data->>'sha256', data->>'url', coalesce(data->>'name','') from records "
                                       f"where project = {lit(p)} and data->>'type' = 'document' and data->>'content_type' not like 'text/html%'")
        for t in types:
            rx = re.compile(t["name_re"])
            hit = {}
            for sha, url, name in rows:
                if rx.search(norm(url, name)):
                    hit.setdefault(sha, url)
            out.writerow([city, level, source, t["type_id"], len(hit), "", "\n".join(list(hit.values())[:5])])
        print(city, level, source, len(rows), "docs scanned", flush=True)
        continue
    # host captures first (one per body), then the text index per type: bounded by host size, not by word frequency
    hosts = "array[" + ",".join(lit(h) for h in names) + "]"
    sql = [f"""create temp table m as select distinct on (content_sha) url, content_sha, is_document from capture
               where host = any({hosts}) and content_sha is not null; create index on m (content_sha); analyze m;"""]
    for t in types:
        q = f"websearch_to_tsquery('english', {lit(t['query'])})"
        if cq:
            q += f" && websearch_to_tsquery('english', {lit(cq)})"
        sql.append(f"""select {lit(t['type_id'])}, m.content_sha, m.url, m.is_document, ts_rank_cd(b.tsv, qq.q)
                  from m join blob b on b.sha256 = m.content_sha, (select {q} q) qq where b.tsv @@ qq.q;""")
    sql.append("""select 'DOC', m.content_sha, m.url, coalesce(b.text_chars, 0) > 200, 0 from m left join blob b on b.sha256 = m.content_sha
                  where m.is_document;""")
    rows = psql("archive", "\n".join(sql))
    docs = {sha: (url, txt == "t") for k, sha, url, txt, _ in rows if k == "DOC"}
    notext = sum(1 for u, txt in docs.values() if not txt)
    for t in types:
        rx = re.compile(t["name_re"])
        hits = sorted((r for r in rows if r[0] == t["type_id"]), key=lambda r: -float(r[4]))
        text_docs = {r[1]: r[2] for r in hits if r[3] == "t"}
        pages = len({r[1] for r in hits if r[3] == "f"})
        # state hosts: a name match alone says nothing about the city, so it counts only with a text match
        name_docs = {} if cq else {sha: u for sha, (u, _) in docs.items() if rx.search(norm(u, ""))}
        both = [u for sha, u in name_docs.items() if sha in text_docs]
        ex = list(dict.fromkeys(both + list(text_docs.values()) + list(name_docs.values())))[:5]
        out.writerow([city, level, source, t["type_id"], len(text_docs.keys() | name_docs.keys()), pages, "\n".join(ex)])
    out.writerow([city, level, source, "NOTEXT", notext, len(docs), ""])
    print(city, level, source, "done", flush=True)
