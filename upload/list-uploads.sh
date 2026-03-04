#!/bin/bash
# List uploads with original filenames, sizes, and dates
UPLOAD_DIR="${UPLOAD_DIR:-./uploads}"

printf "\n%-40s  %10s  %s\n" "FILENAME" "SIZE" "DATE"
printf "%-40s  %10s  %s\n" "$(printf '%0.s─' {1..40})" "──────────" "───────────────────"

for info in "$UPLOAD_DIR"/*.info; do
  [ -f "$info" ] || continue
  id=$(basename "$info" .info)
  datafile="$UPLOAD_DIR/$id"
  [ -f "$datafile" ] || continue

  # Parse filename safely via python3
  filename=$(python3 -c "
import json, sys
try:
    with open(sys.argv[1]) as f:
        data = json.load(f)
    print(data.get('MetaData', {}).get('filename', '(unknown)'))
except Exception:
    print('(unknown)')
" "$info")
  [ -z "$filename" ] && filename="(unknown)"

  # Get size and date safely via python3 (cross-platform)
  read -r size human date < <(python3 -c "
import os, sys, datetime
path = sys.argv[1]
st = os.stat(path)
size = st.st_size
v = float(size)
for u in ['B','KiB','MiB','GiB','TiB']:
    if v < 1024:
        human = f'{v:.1f} {u}'
        break
    v /= 1024
else:
    human = f'{size}B'
dt = datetime.datetime.fromtimestamp(st.st_mtime, tz=datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
print(f'{size} {human} {dt}')
" "$datafile")

  printf "%-40s  %10s  %s\n" "$filename" "$human" "$date"
done
echo ""
