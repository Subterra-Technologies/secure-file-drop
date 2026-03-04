#!/bin/bash
set -euo pipefail

TOKEN_DIR="${TOKEN_DIR:-./tokens}"
UPLOAD_DOMAIN="${UPLOAD_DOMAIN:-upload.example.com}"
UPLOAD_URL="https://${UPLOAD_DOMAIN}"
DEFAULT_EXPIRY_HOURS=24
DEFAULT_MAX_SIZE=16106127360  # 15 GB

LABEL="${1:-upload}"
EXPIRY_HOURS="${2:-$DEFAULT_EXPIRY_HOURS}"
MAX_SIZE="${3:-$DEFAULT_MAX_SIZE}"

# Validate numeric arguments
if ! printf '%s\n' "$EXPIRY_HOURS" | grep -qE '^[0-9]+(\.[0-9]+)?$'; then
  echo "Error: EXPIRY_HOURS must be a number, got: $EXPIRY_HOURS" >&2
  exit 1
fi
if ! printf '%s\n' "$MAX_SIZE" | grep -qE '^[0-9]+$'; then
  echo "Error: MAX_SIZE must be an integer, got: $MAX_SIZE" >&2
  exit 1
fi

# Generate a secure random token
TOKEN=$(openssl rand -hex 24)

# Calculate expiry (cross-platform: try GNU date, fall back to python3)
if VALID_UNTIL=$(date -u -d "+${EXPIRY_HOURS} hours" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null); then
  : # GNU date succeeded
else
  VALID_UNTIL=$(python3 -c "import sys; from datetime import datetime, timezone, timedelta; print((datetime.now(timezone.utc) + timedelta(hours=float(sys.argv[1]))).strftime('%Y-%m-%dT%H:%M:%SZ'))" "$EXPIRY_HOURS")
fi
CREATED=$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || python3 -c "from datetime import datetime, timezone; print(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))")

# Create token directory if needed
mkdir -p "$TOKEN_DIR"

# Write token file using python3 for safe JSON serialization
python3 -c "
import json, sys
data = {
    'created': sys.argv[1],
    'valid_until': sys.argv[2],
    'max_size': int(sys.argv[3]),
    'label': sys.argv[4],
}
with open(sys.argv[5], 'w') as f:
    json.dump(data, f, indent=2)
    f.write('\n')
" "$CREATED" "$VALID_UNTIL" "$MAX_SIZE" "$LABEL" "${TOKEN_DIR}/${TOKEN}.json"

# Format size for display (cross-platform)
HUMAN_SIZE=$(numfmt --to=iec-i "${MAX_SIZE}" 2>/dev/null || python3 -c "
import sys
v = float(sys.argv[1])
for u in ['B','KiB','MiB','GiB','TiB']:
    if v < 1024:
        print(f'{v:.1f} {u}')
        break
    v /= 1024
" "$MAX_SIZE")

echo ""
echo "Token created successfully"
echo "  Label:   ${LABEL}"
echo "  Expires: ${VALID_UNTIL} (${EXPIRY_HOURS}h)"
echo "  Max size: ${HUMAN_SIZE}"
echo ""
echo "  ${UPLOAD_URL}/?token=${TOKEN}"
echo ""
