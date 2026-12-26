# cityspend: one city's spending chain

These scripts follow public money in Bengaluru from sanction to tender to works.

- `scripts/naksha_fetch.py`: gets the public GBA Naksha data.
- `scripts/chain_link.py`: links sanctioned packages to works (by job code) and to KPPP tenders (by title words).
- `scripts/chain_summary.py`: prints the counts.
- `tables/naksha_grants.csv`: 6 grants.
- `tables/package_tender_link.csv`: 295 packages. `match_class` gives the quality of each tender match: `confident`, `ambiguous` or `none`.

A match by title is an indicator. It is not proof of a link. The table of single works is not here, because it names contractors who are persons.
