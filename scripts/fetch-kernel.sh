#!/bin/bash
# Fetch or unpack prebuilt kernel + DTB + vendor_dlkm modules from
# sysretq0/advan-x1-android-mainline CI into prebuilt-kernel/.
#
# Usage:
#   ./scripts/fetch-kernel.sh                      # Download latest CI artifact via gh CLI
#   ./scripts/fetch-kernel.sh path/to/tarball.xz   # Unpack a local advan-x1-aosp-kernel.tar.xz
set -euo pipefail

DEVICE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$DEVICE_DIR/prebuilt-kernel"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if [ -n "${1:-}" ]; then
    TARBALL="$1"
else
    command -v gh >/dev/null 2>&1 || { echo "FATAL: gh CLI not found; pass local tarball path instead" >&2; exit 1; }
    RUN_ID="$(gh run list --repo sysretq0/advan-x1-android-mainline --status success --limit 1 --json databaseId --jq '.[0].databaseId')"
    [ -n "$RUN_ID" ] && [ "$RUN_ID" != "null" ] || { echo "FATAL: no successful CI runs found yet on sysretq0/advan-x1-android-mainline" >&2; exit 1; }
    echo "== Downloading advan-x1-android-mainline-kernel from CI run $RUN_ID =="
    gh run download "$RUN_ID" --repo sysretq0/advan-x1-android-mainline -n advan-x1-android-mainline-kernel -D "$TMP"
    TARBALL="$TMP/advan-x1-aosp-kernel.tar.xz"
fi

[ -f "$TARBALL" ] || { echo "FATAL: tarball not found: $TARBALL" >&2; exit 1; }

rm -rf "$DEST"
mkdir -p "$DEST/dtb" "$DEST/vendor_dlkm"
tar -xJf "$TARBALL" -C "$TMP"

cp -f "$TMP/Image.gz" "$DEST/Image.gz"
cp -f "$TMP/Image" "$DEST/Image"
cp -f "$TMP/mt6789-advan-x1.dtb" "$DEST/dtb/mt6789-advan-x1.dtb"
cp -f "$TMP"/vendor_dlkm/*.ko "$DEST/vendor_dlkm/"
cp -f "$TMP/kernelrelease.txt" "$TMP/ack_sha.txt" "$TMP/sha256sums.txt" "$DEST/" 2>/dev/null || true

echo "Staged prebuilt kernel ($(cat "$DEST/kernelrelease.txt" 2>/dev/null || echo unknown)) -> $DEST"
ls -lh "$DEST/Image.gz" "$DEST/dtb/mt6789-advan-x1.dtb"
echo "vendor_dlkm modules: $(find "$DEST/vendor_dlkm" -maxdepth 1 -name '*.ko' | wc -l)"
