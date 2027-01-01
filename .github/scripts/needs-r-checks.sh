#!/usr/bin/env bash
# needs-r-checks.sh: reads the changed paths of a pull request, one a line, and prints false only when
# every path is one that never needs the R checks; any other path, or no path, prints true.
# The paths that never need them: Markdown at the top, docs/, llms.txt, LICENSE, .github/dependabot.yml.
set -uo pipefail
seen=0
while IFS= read -r path; do
  [ -n "$path" ] || continue
  seen=1
  case $path in
    docs/* | llms.txt | LICENSE | .github/dependabot.yml) ;;
    */*) echo true; exit 0 ;;
    *.md) ;;
    *) echo true; exit 0 ;;
  esac
done
if [ "$seen" = 1 ]; then echo false; else echo true; fi
