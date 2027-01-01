#!/usr/bin/env bash
# Scans a folder with ClamAV: 0 = clean, 1 = something found (lines "file: name FOUND"), 2 = the scan
# did not work. First proves that the scanner finds the harmless EICAR test file.
set -uo pipefail
db=/var/lib/clamav # the only folder Ubuntu lets freshclam write in
cache=$HOME/clamdb
{
  if ! command -v clamscan; then
    sudo apt-get update -q && sudo apt-get install -q -y --no-install-recommends clamav clamav-freshclam || exit 2
  fi
  sudo systemctl stop clamav-freshclam || true
  mkdir -p "$cache"
  [ -f "$db/main.cvd" ] || sudo cp "$cache"/* "$db"/ || echo "no virus lists from an earlier run"
  sudo chown -R clamav:clamav "$db"
  # Lists from an earlier run still work when the mirror does not answer now.
  sudo freshclam || echo "no new virus lists"
  cp "$db"/*.c[vl]d "$cache"/ || true
  eicar=$(mktemp -d)
  # In two parts, so no scanner mistakes this script for it.
  printf '%s%s' 'X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-' 'ANTIVIRUS-TEST-FILE!$H+H*' > "$eicar/eicar"
  clamscan --database="$db" --no-summary "$eicar"
  [ $? -eq 1 ] || { echo "the scanner does not find the test file"; exit 2; }
} >&2
# Large files and deep archives are scanned in full; what is too large to scan counts as found.
clamscan --database="$db" --recursive --infected --no-summary --alert-encrypted-archive=yes \
  --max-filesize=2000M --max-scansize=4000M --max-files=100000 --max-scantime=900000 \
  --alert-exceeds-max=yes "$1"
