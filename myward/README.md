# myward: one page per ward

## Delhi MCD v0 (status 25 Dec 2026)

The generator `build.py` writes one printable HTML page for each of the 250 MCD wards and an index. It writes to `out/delhi/`. Git ignores this folder.

### Build

```text
python3 -m venv .venv && .venv/bin/pip install 'psycopg[binary]'
.venv/bin/python build.py            # read the databases, write data/delhi.json, render, run the self-check
.venv/bin/python build.py --cached   # render again from data/delhi.json
```

The build takes about 70 seconds. It uses one database connection at a time. It needs no server: open `out/delhi/index.html`.
The self-check stops the build if the ward count is not 250, if a ward has no page or no councillor, or if the school counts do not match.
The build also writes `data/cities-with-ward-maps.csv`. This file lists the 3,858 urban bodies with a ward map (next step).

### Layers on each page

| Layer | Source | How it attaches to a ward |
|---|---|---|
| Ward outline, area | `civic.city_wards` (vonter, 2022 map) | the ward itself |
| Councillor | `civic.councillor` (MCD 2022, 12 seats changed in the 2025 bye-election) | ward number |
| MLA, MP | `civic.seat` geometry, `civic.seat_member`, `mcp.mplads_work` | boundary overlap, seats with 10 % or more of the ward |
| Booth level officers (count) | `civic.blo_ward` | ward number |
| MPLADS | `mcp.mplads_work` (17th and 18th Lok Sabha) | totals of the seat; works that name the ward in the description |
| Tenders | Delhi government e-procurement portal in `scrape_hub` | ward name in tender title or location |
| Schools | `udise` (open schools, latest year) | UDISE+ ward name, else ward name in locality or school name |
| Health facilities | `products` hospitaldoor | boundary (PostGIS), only points marked `exact` |
| MGNREGA | `scrape_hub` mgnrega | no data: it is a rural scheme, and no Delhi rows exist |

A page section shows "No data" when its layer has no row for the ward.

### Coverage (250 wards)

Councillor, MLA, MP, booth level officers and MPLADS seat totals: 250. Health facilities: 248. Tenders: 232. Schools: 229. MPLADS works that name the ward: 107. MGNREGA: 0.

### Known gaps

- UDISE school coordinates in Delhi fall on about 100 points. A boundary join is not valid. 4,946 of 5,616 open schools are placed by name. UDISE ward names come from the older 272-ward map, so some do not match.
- 2,704 of 6,502 Delhi health facilities have no exact location (mostly sub-centres). They are not placed.
- Tenders and MPLADS works are placed by name only. A common place name can match a work that is not in the ward.
- MPLADS has no ward field. The totals are for the whole Lok Sabha seat.
- Tender values for the Delhi portal are those that the tender notice states.
- The NDMC and the Cantonment Board are not MCD wards. They have no page.
