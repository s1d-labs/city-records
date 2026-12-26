# citylaws: city laws, policies and notifications

These scripts count which public documents the lab archive holds, for each city and document type.

- `cities.csv`: cities and their websites. `doctypes.csv`: document types and search words.
- `inventory.py`: counts the documents. `matrix.py`: makes the city and type table. `peek.py`: prints first words for a check by hand.
- `checks.sh`, `checks.tsv`: one search for each named document.
- `ocr_trial.py`, `ocr_summary.py`: read scanned documents and count the results.

The hit list, the lists of scanned files, the gap table and the draft report are not here.
