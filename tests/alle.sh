#!/bin/sh
# Alle Unit-Tests – jede Testdatei in EIGENEM Python-Prozess: die Module setzen beim Import Pfade/Umgebung
# (DASH_GRUPPEN, DASH_GERAETE, …) und die dashboard-Module lesen diese einmalig; zusammen in einem Prozess
# würden sie sich gegenseitig stören.
# Aufruf aus dem Repo:  sh tests/alle.sh            (im Image linux-dashboard:local, ohne Netz, ohne Host-Zugriff)
set -e
cd "$(dirname "$0")/.."
fehler=0
for t in tests/test_*.py; do
  m="tests.$(basename "$t" .py)"
  printf '%-32s ' "$m"
  if out=$(docker run --rm -v "$PWD":/w:ro -w /w --network none --entrypoint python3 linux-dashboard:local -m unittest "$m" 2>&1); then
    echo "$out" | grep -E "^Ran " | tr '\n' ' '; echo "OK"
  else
    echo "FEHLER"; echo "$out" | tail -25; fehler=1
  fi
done
exit $fehler
