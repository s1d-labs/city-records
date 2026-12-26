#!/usr/bin/env python3
"""My Area v0, Delhi MCD: one printable HTML page per ward, plus an index.

Run:  .venv/bin/python build.py            (fetch + render + self-check)
      .venv/bin/python build.py --cached   (render from data/delhi.json)
Needs: psycopg (see README), ~/.pgpass for 127.0.0.1. Uses one database connection at a time.
Output: out/delhi/ward-<N>.html and out/delhi/index.html (folder is in .gitignore).
"""
import html, json, os, re, sys, datetime
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data", "delhi.json")
OUT = os.path.join(ROOT, "out", "delhi")
BODY = "X-DL-MCD"          # civic.ulb code of the Municipal Corporation of Delhi (250 wards, 2022 map)
# seat number (civic.seat, kind PC, Delhi) -> constituency text used by mcp.mplads_work
PC_MPLADS = {1: "CHANDINI CHOWK", 2: "NORTH EAST DELHI", 3: "EAST DELHI", 4: "NEW DELHI",
             5: "NORTH WEST DELHI(SC)", 6: "WEST DELHI", 7: "SOUTH DELHI"}


def connect(db):
    import psycopg
    return psycopg.connect(host="127.0.0.1", dbname=db, autocommit=True)


def pg_pat(name):  # prefilter for Postgres (loose)
    return re.sub(r"\\ ", "[[:space:]]+", re.sub(r"-", "[-[:space:]]?", re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\1", name)))


def py_pat(name):
    p = re.escape(name).replace(r"\-", r"[-\s]?").replace(r"\ ", r"\s+")
    return re.compile(r"(?<![A-Za-z0-9])" + p + r"(?![A-Za-z0-9])", re.I)


def make_matcher(wards):
    pats = [(w["no"], w["name"].lower(), py_pat(w["name"])) for w in wards]

    def match(text):
        hit = [(no, nm) for no, nm, p in pats if p.search(text)]
        # longest name wins: "Hari Nagar" is dropped when "Hari Nagar Extension" also matches
        return sorted(no for no, nm in hit if not any(nm != o and nm in o for _, o in hit))
    return match


def num(s):
    try:
        return float(str(s).replace(",", "").replace("INR", "").strip())
    except ValueError:
        return None


def place_schools(schools, wards, match):
    """UDISE Delhi coordinates fall on about 100 points, so a boundary join is not valid for schools.
    Place by the ward text of UDISE (old 272-ward names; 'NNN-E ' prefix removed), else by a 2022 ward name in locality or school name."""
    norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())
    by_name = {norm(w["name"]): w["no"] for w in wards}
    out = []
    for r in schools:
        no = by_name.get(norm(re.sub(r"^\d+-?[ENS]?\s*", "", r[9] or "")))
        how = "ward field"
        if no is None:
            hit = match(r[10]) or match(r[1])
            no, how = (hit[0], "name in locality or school name") if len(hit) == 1 else (None, None)
        if no is not None:
            out.append([r[0], no, how])
    return out


def fetch():
    d = {}
    with connect("udise") as c:  # open schools of Delhi, latest year
        d["schools"] = c.execute("""select s.school_id, s.name, s.mgmt, s.category, s.lat, s.lon,
            f.enrol_total, f.teachers_total, f.ptr, s.ward, coalesce(s.locality,'') from directory.schools s
            left join directory.school_facts f using (school_id)
            where s.state='DELHI' and s.is_open=1 and s.lat is not null and s.lon is not null""").fetchall()
    with connect("products") as c:  # health facilities of Delhi
        d["facilities"] = c.execute("""select id, name, kind, ownership, lat, lon, beds, phone
            from hospitaldoor.facility where state='Delhi' and geo='exact' and lat is not null and lon is not null""").fetchall()
        d["fac_all"] = c.execute("select count(*) from hospitaldoor.facility where state='Delhi'").fetchone()[0]
    with connect("civic") as c:
        w = c.execute("""select ward_no::int, ward_name from civic.city_wards where local_body_code=%s order by 1""", (BODY,)).fetchall()
        d["wards"] = [{"no": a, "name": b} for a, b in w]
        d["lgd_wards"] = c.execute("select lgd_wards from civic.ulb where local_body_code=%s", (BODY,)).fetchone()[0]
    match = make_matcher(d["wards"])
    d["school_w"] = place_schools(d["schools"], d["wards"], match)
    with connect("scrape_hub") as c:
        rows = c.execute("""select term, constituency, mp_label, description, category, sanctioned, actual, completed,
            sanction_date, agency from mcp.mplads_work where house='2' and term in ('ls18','ls17') and state ilike 'delhi%%'""").fetchall()
        d["mplads"] = [[str(x) if isinstance(x, datetime.date) else (float(x) if hasattr(x, "as_tuple") else x) for x in r] for r in rows]
        pre = "\\m(?:" + "|".join(pg_pat(x["name"]) for x in d["wards"]) + ")\\M"
        rows = c.execute("""select tid, title, loc, org, tval, pub, stage from (
              select coalesce(data->'details'->'fields'->>'tender_id', data->'list'->>'tender_id') tid,
                coalesce(data->'details'->'fields'->>'tender_title', data->'list'->>'title') title,
                data->'details'->'fields'->>'location' loc,
                coalesce(data->'details'->'fields'->>'org_name', data->>'org_name') org,
                data->'details'->'fields'->>'tender_value' tval,
                data->'details'->'fields'->>'published_date' pub,
                coalesce(data->'details'->'fields'->>'stage', data->'list'->>'stage') stage
              from public.records where project='gepnic-govtprocurement-delhi') t
            where coalesce(title,'') || ' ' || coalesce(loc,'') ~* %s""", (pre,)).fetchall()
        d["tender_total"] = c.execute("select count(*) from public.records where project='gepnic-govtprocurement-delhi'").fetchone()[0]
    seen, tend = set(), []
    for tid, title, loc, org, tval, pub, stage in rows:
        if tid in seen:
            continue
        seen.add(tid)
        nos = match((title or "") + " " + (loc or ""))
        if nos:
            try:
                dt = datetime.datetime.strptime((pub or "")[:11], "%d-%b-%Y").date().isoformat()
            except ValueError:
                dt = None
            tend.append({"id": tid, "title": title, "org": org, "value": num(tval), "date": dt, "stage": stage, "wards": nos})
    d["tenders"] = tend
    # civic: join by boundary in Postgres (PostGIS). No temp tables are allowed there, so points go in as arrays.
    W = "(select ward_no::int no, ward_name name, geom g4, st_transform(geom,32643) g from civic.city_wards where local_body_code=%s)"
    PTS = "unnest(%s::int[], %s::float8[], %s::float8[]) p(i, lat, lon) cross join lateral (select st_setsrid(st_makepoint(p.lon,p.lat),4326) pt) q"
    with connect("civic") as c, c.cursor() as cur:
        out = {}
        for key, rows in (("fac_w", d["facilities"]),):  # one ward per point (edge points go to the lower number)
            lat_i, lon_i = (4, 5)
            out[key] = [[rows[i][0], no, x, y] for i, no, x, y in cur.execute(
                f"""select distinct on (p.i) p.i, w.no, st_x(st_transform(q.pt,32643)), st_y(st_transform(q.pt,32643))
                    from {PTS} join {W} w on st_covers(w.g4, q.pt) order by p.i, w.no""",
                (list(range(len(rows))), [r[lat_i] for r in rows], [r[lon_i] for r in rows], BODY)).fetchall()]
        out["geo"] = {r[0]: {"path": r[1], "bbox": list(r[2:6]), "km2": r[6]} for r in cur.execute(
            """select no, st_assvg(st_simplifypreservetopology(g, 8), 0, 0), st_xmin(g), st_ymin(g), st_xmax(g), st_ymax(g), st_area(g)/1e6 from """ + W + " w", (BODY,)).fetchall()}
        for kind in ("AC", "PC"):
            out[kind] = cur.execute("""select w.no, s.no, s.name, st_area(st_intersection(w.g, st_makevalid(st_transform(s.geom,32643))))/st_area(w.g)
                from """ + W + """ w join civic.seat s on s.kind=%s and s.state_code='7' and st_intersects(w.g4, s.geom) order by 1, 4 desc""", (BODY, kind)).fetchall()
        out["mla"] = cur.execute("select no, name, party from civic.seat_member where kind='AC' and state_code='7'").fetchall()
        out["councillors"] = cur.execute("""select ward_int, name, party, reservation, election, stale, votes, margin from civic.councillor
            where local_body_code=%s""", (BODY,)).fetchall()
        out["blo"] = cur.execute("select ward::int, count(*) from civic.blo_ward where local_body_code=%s and ward ~ '^[0-9]+$' group by 1", (BODY,)).fetchall()
        d["civic"] = {k: [list(r) if isinstance(r, tuple) else r for r in v] if isinstance(v, list) else v for k, v in out.items()}
        d["n_points"] = {"schools_total": len(d["schools"]), "fac_total": len(d["facilities"])}
    with connect("civic") as c, open(os.path.join(ROOT, "data", "cities-with-ward-maps.csv"), "w") as f:  # next step: every city with a ward map
        os.makedirs(os.path.dirname(DATA), exist_ok=True)
        with c.cursor().copy("""copy (select local_body_code, name, type_name, state_name, district_name, lgd_wards, map_wards, map_source, map_vintage, map_status, map_draft
            from civic.ulb_coverage where map_wards > 0 order by state_name, name) to stdout with csv header""") as cp:
            f.write("".join(bytes(x).decode() for x in cp))
    d["built"] = datetime.date.today().isoformat()
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    json.dump(d, open(DATA, "w"), default=str)
    return d


# ---------- rendering ----------
E = html.escape


def inr(x):
    if x is None:
        return "no value"
    return f"Rs {x/1e7:,.2f} crore" if x >= 1e7 else f"Rs {x/1e5:,.2f} lakh" if x >= 1e5 else f"Rs {x:,.0f}"


CSS = """
@page{size:A4;margin:12mm}
body{font:13px/1.45 system-ui,Segoe UI,sans-serif;color:#111;max-width:820px;margin:0 auto;padding:16px}
h1{font-size:24px;margin:0}h2{font-size:15px;border-bottom:2px solid #111;padding-bottom:2px;margin:18px 0 6px}
.sub{color:#555}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:3px 6px;text-align:left;vertical-align:top}
th{background:#f2f2f2}.n{text-align:right;white-space:nowrap}.nodata{background:#fff3cd;padding:4px 8px}
.row{display:flex;gap:16px;align-items:flex-start}svg{border:1px solid #ccc;background:#fafafa}
section{break-inside:avoid-page}small{color:#555}a{color:#111}
@media print{a{text-decoration:none}body{padding:0}}
"""


def page(title, body):
    return f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>{E(title)}</title><style>{CSS}</style><body>{body}</body></html>"


def table(head, rows, num_cols=()):
    h = "".join(f"<th{' class=n' if i in num_cols else ''}>{E(x)}</th>" for i, x in enumerate(head))
    b = "".join("<tr>" + "".join(f"<td{' class=n' if i in num_cols else ''}>{E(str(x))}</td>" for i, x in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><tr>{h}</tr>{b}</table>"


def nodata(why):
    return f"<p class=nodata>No data. {E(why)}</p>"


def build_indexes(d):
    """Group every layer by ward number once."""
    c = d["civic"]
    ix = {"sch": defaultdict(list), "fac": defaultdict(list), "AC": defaultdict(list), "PC": defaultdict(list), "tend": defaultdict(list), "mp_w": defaultdict(list)}
    sch = {r[0]: r for r in d["schools"]}
    fac = {r[0]: r for r in d["facilities"]}
    for sid, w, how in d["school_w"]:
        ix["sch"][w].append((sch[sid], how, None))
    for fid, w, x, y in c["fac_w"]:
        ix["fac"][w].append((fac[fid], x, y))
    for k in ("AC", "PC"):
        for w, no, name, share in c[k]:
            if share >= 0.10:  # ignore slivers under 10 % of the ward
                ix[k][w].append((no, name, share))
    for t in d["tenders"]:
        for w in t["wards"]:
            ix["tend"][w].append(t)
    match = make_matcher(d["wards"])
    for r in d["mplads"]:
        for w in match(r[3] or ""):
            ix["mp_w"][w].append(r)
    cur = {}
    for w, name, party, res, el, stale, votes, margin in c["councillors"]:
        if not stale:
            cur[w] = (name, party, res, el, votes, margin)
    old = {w: (name, el) for w, name, party, res, el, stale, votes, margin in c["councillors"] if stale}
    ix["cur"], ix["old"] = cur, old
    ix["mla"] = {no: (name, party) for no, name, party in c["mla"]}
    ix["blo"] = dict(c["blo"])
    return ix


def mp_summary(d):
    """Per Lok Sabha seat: MP (18th Lok Sabha), works and money of the 18th term."""
    s = {}
    for no, cname in PC_MPLADS.items():
        rows = [r for r in d["mplads"] if r[0] == "ls18" and r[1] == cname]
        if rows:
            s[no] = {"mp": rows[0][2], "works": len(rows), "sanctioned": sum(r[5] or 0 for r in rows),
                     "done": sum(1 for r in rows if r[7])}
    return s


def ward_page(w, d, ix, mps):
    no, name = w["no"], w["name"]
    g = d["civic"]["geo"][str(no)] if str(no) in d["civic"]["geo"] else d["civic"]["geo"][no]
    parts = [f"<h1>Ward {no}: {E(name)}</h1><div class=sub>Municipal Corporation of Delhi, 2022 ward map. Area {g['km2']:.2f} km2.</div>"]
    # map
    x0, y0, x1, y1 = g["bbox"]
    pad = max(x1 - x0, y1 - y0) * 0.06
    vb = f"{x0-pad:.0f} {-(y1+pad):.0f} {x1-x0+2*pad:.0f} {y1-y0+2*pad:.0f}"
    r = max(x1 - x0, y1 - y0) / 160
    dots = "".join(f"<circle cx='{x:.0f}' cy='{-y:.0f}' r='{r:.0f}' fill='#c62828'/>" for _, x, y in ix["fac"].get(no, []))
    svg = f"<svg viewBox='{vb}' width=300 height=300 role=img aria-label='Ward outline'><path d='{g['path']}' fill='#e8e8e8' stroke='#111' stroke-width='{r/2:.0f}'/>{dots}</svg>"
    # officials
    cur = ix["cur"].get(no)
    off = []
    if cur:
        off.append(["Councillor", cur[0], f"{cur[1]}; seat: {cur[2] or 'not stated'}; {cur[3]}"])
        if no in ix["old"]:
            off.append(["Earlier holder", ix["old"][no][0], f"{ix['old'][no][1]} (seat changed in the 2025 bye-election)"])
    for a, an, share in ix["AC"].get(no, []):
        m = ix["mla"].get(a)
        off.append(["MLA", m[0] if m else "no name in data", f"{m[1] if m else ''} AC {a} {an.title()} ({share:.0%} of ward)"])
    for p, pn, share in ix["PC"].get(no, []):
        m = mps.get(p)
        off.append(["MP (Lok Sabha)", m["mp"] if m else "no name in data", f"{pn.title()} ({share:.0%} of ward)"])
    nb = ix["blo"].get(no)
    off.append(["Booth level officers", f"{nb} on record" if nb else "no data", "Election Commission part list"])
    o = table(["Role", "Name", "Detail"], off)
    # money
    money = ["<h3>MGNREGA</h3>" + nodata("MGNREGA is a rural scheme. The data has no Delhi rows, and MCD wards are urban.")]
    pcs = [(p, pn) for p, pn, _ in ix["PC"].get(no, [])]
    mp_rows = [[pn.title(), mps[p]["mp"], mps[p]["works"], f"{mps[p]['done']}", inr(mps[p]["sanctioned"])] for p, pn in pcs if p in mps]
    h = "<h3>MPLADS (MP local area development funds)</h3>"
    h += table(["Lok Sabha seat", "MP", "Works", "Completed", "Sanctioned"], mp_rows, (2, 3, 4)) if mp_rows else nodata("No MPLADS rows for the Lok Sabha seat of this ward.")
    h += "<p><small>The numbers cover the whole seat (18th Lok Sabha). MPLADS works have no ward field.</small></p>"
    mw = ix["mp_w"].get(no, [])
    if mw:
        mw = sorted(mw, key=lambda r: -(r[5] or 0))
        h += f"<p>{len(mw)} MPLADS work(s) of the 17th and 18th Lok Sabha name this ward in the description (name match, not a boundary match).</p>"
        h += table(["Term", "Description", "Sanctioned"], [[r[0], (r[3] or "")[:110], inr(r[5])] for r in mw[:8]], (2,))
    money.append(h)
    td = sorted(ix["tend"].get(no, []), key=lambda t: t["date"] or "", reverse=True)
    h = "<h3>Tenders (Delhi government e-procurement portal)</h3>"
    if td:
        tot = sum(t["value"] or 0 for t in td)
        h += f"<p>{len(td)} tender(s) name this ward in the title or location (name match, not a boundary match). Total listed value {inr(tot)} for {sum(1 for t in td if t['value'])} tender(s) with a value. Latest {min(len(td), 10)}:</p>"
        h += table(["Date", "Title", "Agency", "Value"], [[t["date"] or "", (t["title"] or "")[:120], t["org"] or "", inr(t["value"])] for t in td[:10]], (3,))
    else:
        h += nodata("No tender title or location on the Delhi portal names this ward.")
    money.append(h)
    # schools
    sc = ix["sch"].get(no, [])
    if sc:
        by = defaultdict(lambda: [0, 0, 0])
        for s, _, _ in sc:
            b = by[s[2]]
            b[0] += 1
            b[1] += s[6] or 0
            b[2] += s[7] or 0
        sch = "<p><small>Placed by the ward name in UDISE+ (names of the older ward map) or by a ward name in locality or school name. Open schools only.</small></p>" + table(["Management", "Schools", "Pupils", "Teachers"], [[k, *v] for k, v in sorted(by.items(), key=lambda kv: -kv[1][0])], (1, 2, 3))
        big = sorted(sc, key=lambda t: -(t[0][6] or 0))[:12]
        sch += f"<p>Largest {len(big)} by pupils:</p>" + table(["School", "Management", "Pupils", "Teachers"], [[s[1], s[2], s[6] if s[6] is not None else "", s[7] if s[7] is not None else ""] for s, _, _ in big], (2, 3))
    else:
        sch = nodata("No open school of the UDISE+ list is placed in this ward.")
    # health
    fc = ix["fac"].get(no, [])
    if fc:
        kinds = defaultdict(int)
        for f, _, _ in fc:
            kinds[f[2]] += 1
        hl = table(["Kind", "Count"], sorted(kinds.items(), key=lambda kv: -kv[1]), (1,))
        major = [f for f, _, _ in fc if f[2] in ("hospital", "district_hospital", "medical_college_hospital", "chc", "phc", "urban_health_centre", "dispensary", "nursing_home", "sub_district_hospital")]
        major.sort(key=lambda f: -(f[6] or 0))
        if major:
            hl += f"<p>Hospitals and clinics (first {min(15, len(major))} of {len(major)}, largest by beds):</p>" + table(
                ["Name", "Kind", "Ownership", "Beds"], [[f[1], f[2], f[3] or "", f[6] if f[6] is not None else ""] for f in major[:15]], (3,))
    else:
        hl = nodata("No health facility of the registry lies inside this ward.")
    parts += [f"<div class=row>{svg}<div><small>Red: health facilities with an exact location. Grey: ward boundary (2022 map, source: civic.city_wards).</small></div></div>",
              "<section><h2>Officials</h2>" + o + "</section>",
              "<section><h2>Money</h2>" + "".join(money) + "</section>",
              f"<section><h2>Schools ({len(sc)})</h2>" + sch + "</section>",
              f"<section><h2>Health facilities ({len(fc)})</h2>" + hl + "</section>",
              f"<hr><small>Built {d['built']} from the lab databases: civic (ward map, councillors, MLAs, booth officers), udise, hospitaldoor, mcp MPLADS, scrape_hub Delhi tenders. "
              "Health facilities with an exact location are placed by boundary (PostGIS). Schools (UDISE coordinates are not usable in Delhi), tenders and MPLADS descriptions are placed by ward name only. <a href='index.html'>All wards</a></small>"]
    return page(f"Ward {no} {name}", "".join(parts)), {
        "councillor": bool(cur), "mla": bool(ix["AC"].get(no)), "mp": any(p in mps for p, _ in pcs), "blo": bool(nb),
        "mplads_seat": bool(mp_rows), "mplads_ward": bool(mw), "tenders": bool(td), "schools": bool(sc), "health": bool(fc)}


def render(d):
    os.makedirs(OUT, exist_ok=True)
    ix, mps = build_indexes(d), None
    mps = mp_summary(d)
    cov, rows = defaultdict(int), []
    for w in d["wards"]:
        h, c = ward_page(w, d, ix, mps)
        open(os.path.join(OUT, f"ward-{w['no']}.html"), "w").write(h)
        for k, v in c.items():
            cov[k] += v
        cur = ix["cur"].get(w["no"])
        rows.append([f"<a href='ward-{w['no']}.html'>{w['no']}</a>", E(w["name"]), E(cur[0]) if cur else "no data", E(cur[1]) if cur else "",
                     len(ix["sch"].get(w["no"], [])), len(ix["fac"].get(w["no"], [])), len(ix["tend"].get(w["no"], []))])
    n = len(d["wards"])
    labels = {"councillor": "Councillor", "mla": "MLA", "mp": "MP", "blo": "Booth level officers", "mplads_seat": "MPLADS (seat totals)",
              "mplads_ward": "MPLADS works naming the ward", "tenders": "Tenders naming the ward", "schools": "Schools", "health": "Health facilities"}
    ct = table(["Layer", "Wards with data", "Share"], [[labels[k], cov[k], f"{cov[k]/n:.0%}"] for k in labels], (1, 2)) + \
        "<p>MGNREGA: no data for any ward (rural scheme, no Delhi rows).</p>"
    body = "".join(f"<tr>{''.join(f'<td>{x}</td>' for x in r)}</tr>" for r in rows)
    idx = (f"<h1>My Area: Delhi MCD wards</h1><div class=sub>{n} wards, built {d['built']}. One printable page per ward.</div><h2>Coverage</h2>{ct}"
           f"<h2>Wards</h2><table><tr><th>No</th><th>Ward</th><th>Councillor</th><th>Party</th><th>Schools</th><th>Health</th><th>Tenders</th></tr>{body}</table>")
    open(os.path.join(OUT, "index.html"), "w").write(page("My Area: Delhi MCD wards", idx))
    json.dump({"wards": n, "coverage": dict(cov), "share": {k: round(v / n, 3) for k, v in cov.items()}},
              open(os.path.join(OUT, "coverage.json"), "w"), indent=1)
    return cov


def check(d, cov):
    n = len(d["wards"])
    files = [f for f in os.listdir(OUT) if re.fullmatch(r"ward-\d+\.html", f)]
    assert n == d["lgd_wards"] == 250, (n, d["lgd_wards"])
    assert len(files) == n and {w["no"] for w in d["wards"]} == set(range(1, n + 1)), "page per ward"
    assert cov["councillor"] == n, "every ward has a current councillor"
    c = d["civic"]
    assert len(d["school_w"]) <= len(d["schools"]) and len(c["fac_w"]) <= len(d["facilities"])
    ix = build_indexes(d)
    assert sum(len(v) for v in ix["sch"].values()) == len(d["school_w"]), "school sums match"
    for f in files:  # no leaked python values in any page
        t = open(os.path.join(OUT, f)).read()
        assert "None" not in t and "NaN" not in t, f
    print(f"self-check ok: {n} wards, {len(files)} pages; schools {len(d['school_w'])}/{len(d['schools'])} placed, "
          f"facilities {len(c['fac_w'])}/{len(d['facilities'])} exact points inside wards (of {d['fac_all']} in Delhi)")


if __name__ == "__main__":
    d = json.load(open(DATA)) if "--cached" in sys.argv else fetch()
    d["civic"]["geo"] = {int(k): v for k, v in d["civic"]["geo"].items()}
    cov = render(d)
    check(d, cov)
    print({k: f"{v}/{len(d['wards'])}" for k, v in cov.items()})
