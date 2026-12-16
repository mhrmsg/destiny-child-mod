#!/usr/bin/env bash
# Monthly Outbound Egress Fuse for Public VPS Deployment
# Automatically stops /opt/destiny-child if host monthly outbound TX exceeds LIMIT_TB (default 8 TB)
set -euo pipefail

DEPLOY_DIR="${DC_DEPLOY_DIR:-/opt/destiny-child}"
LIMIT_TB="${DC_EGRESS_LIMIT_TB:-8}"
STATE_DIR="/var/lib/dc-egress-guard"
mkdir -p "$STATE_DIR"

MONTH="$(date +%Y-%m)"
IFACE="$(ip route show default | awk '/default/ {print $5; exit}')"
[ -z "$IFACE" ] && exit 0

CUR_TX="$(cat "/sys/class/net/${IFACE}/statistics/tx_bytes" 2>/dev/null || echo 0)"
BASE_FILE="${STATE_DIR}/base_${MONTH}.txt"
LAST_FILE="${STATE_DIR}/last_tx.txt"
ACC_FILE="${STATE_DIR}/acc_${MONTH}.txt"

if [ ! -f "$BASE_FILE" ]; then
  echo "$CUR_TX" > "$BASE_FILE"
  echo "$CUR_TX" > "$LAST_FILE"
  echo "0" > "$ACC_FILE"
  exit 0
fi

LAST_TX="$(cat "$LAST_FILE" 2>/dev/null || echo "$CUR_TX")"
ACC="$(cat "$ACC_FILE" 2>/dev/null || echo 0)"
if [ "$CUR_TX" -ge "$LAST_TX" ]; then
  DELTA=$((CUR_TX - LAST_TX))
else
  DELTA="$CUR_TX"
fi
ACC=$((ACC + DELTA))
echo "$CUR_TX" > "$LAST_FILE"
echo "$ACC" > "$ACC_FILE"

LIMIT_BYTES=$((LIMIT_TB * 1024 * 1024 * 1024 * 1024))
if [ "$ACC" -ge "$LIMIT_BYTES" ]; then
  logger -t dc-egress-guard "MONTHLY EGRESS EXCEEDED ${LIMIT_TB}TB ($ACC bytes) -> STOPPING ${DEPLOY_DIR}"
  cd "$DEPLOY_DIR" && docker compose down || true
fi
