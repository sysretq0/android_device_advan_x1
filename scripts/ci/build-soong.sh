#!/usr/bin/env bash
# Shared Soong build wrapper for aosp-recovery, aosp-vendor-oss, and aosp-subsystem-hals CI.
# Caller sets any TARGET_* / BOARD_* / USE_CCACHE variables and passes Make targets as "$@".
set -euo pipefail

TOP="${GITHUB_WORKSPACE}/los"
STORAGE_MODE="${STORAGE_MODE:-twin}"
TWIN=true
if [ "${STORAGE_MODE}" = "pristine" ]; then
  TWIN=false
fi

cd "${TOP}"
set +u
# shellcheck source=/dev/null
source build/envsetup.sh
# shellcheck source=/dev/null
source vendor/lineage/vars/aosp_target_release

export TARGET_ADVAN_X1_TWIN_STORAGE="${TWIN}"

(
  while sleep 60; do
    MEM=$(free -m | awk '/Mem:/ {printf "ram=%d/%dM(avail=%dM)", $3, $2, $7} /Swap:/ {printf " swap=%d/%dM", $3, $2}')
    TOP_PROCS=$(ps -eo comm=,rss= --sort=-rss | head -n 4 | awk '{printf "%s(%dM) ", $1, $2/1024}')
    echo "[heartbeat $(date -u +%H:%M:%S)] ${MEM} | top-rss: ${TOP_PROCS}"
  done
) &
HB_PID=$!
trap 'kill "${HB_PID}" 2>/dev/null || true' EXIT

# shellcheck disable=SC2154
lunch "lineage_x1_mainline-${aosp_target_release}-userdebug"
echo "=== Building targets: $* ==="
m -j"$(nproc)" -k ALLOW_MISSING_DEPENDENCIES=true "$@"

if [ "${USE_CCACHE:-0}" = "1" ]; then
  ccache -s
fi
swapon --show || true
free -h
df -h
