#!/bin/sh
# One named-document search per city and type (checks.tsv) across the whole archive -> out/checks.txt
cd "$(dirname "$0")"
tail -n +2 checks.tsv | while IFS="$(printf '\t')" read -r c t q; do
  echo "## $c $t $q"; timeout 120 archive search "$q" --docs --limit 3 2>&1 | grep -E '^[0-9]{4}-' | cut -c1-200
done > out/checks.txt
