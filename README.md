# city-records

Public records of Indian cities: scripts and tables from three pieces of work.

| Folder | What | Status |
|---|---|---|
| `cityspend/` | The spending chain in Bengaluru, from sanction to tender to works | First version |
| `citylaws/` | Which city laws, policies and notifications are in the web archive | In review |
| `myward/` | One printable page for each of the 250 MCD wards in Delhi | First version |

Tables and pages that name persons are not in this repo. The scripts read the lab databases, so they need lab access.

`crawl.py`, `family.py`, `setup_family.py`, `scrape.json` and `tests/` are the unchanged example from the family template.
There is no city crawler for the scrape pool yet. Do not run the setup workflow before one is written.
