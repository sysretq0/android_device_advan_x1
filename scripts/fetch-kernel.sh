#!/bin/bash
# Fetch or unpack prebuilt kernel + DTB + vendor_dlkm modules from
# sysretq0/advan-x1-android-mainline (rolling ci-bringup release or local tarball)
# into prebuilt-kernel/.
#
# Usage:
#   ./scripts/fetch-kernel.sh                      # Download rolling ci-bringup release
#   ./scripts/fetch-kernel.sh path/to/tarball.xz   # Unpack a local advan-x1-aosp-kernel.tar.xz
set -euo pipefail

DEVICE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$DEVICE_DIR/prebuilt-kernel"
RELEASE_URL="${KERNEL_RELEASE_URL:-https://github.com/sysretq0/advan-x1-android-mainline/releases/download/ci-bringup/advan-x1-aosp-kernel.tar.xz}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if [ -n "${1:-}" ]; then
    TARBALL="$1"
else
    TARBALL="$TMP/advan-x1-aosp-kernel.tar.xz"
    echo "== Downloading advan-x1-aosp-kernel.tar.xz from ci-bringup release =="
    if ! curl -fsSL --retry 3 -o "$TARBALL" "$RELEASE_URL"; then
        echo "ci-bringup release unavailable; falling back to gh workflow artifact..."
        command -v gh >/dev/null 2>&1 || { echo "FATAL: release fetch failed and gh CLI not found" >&2; exit 1; }
        RUN_ID="$(gh run list --repo sysretq0/advan-x1-android-mainline --status success --limit 1 --json databaseId --jq '.[0].databaseId')"
        [ -n "$RUN_ID" ] && [ "$RUN_ID" != "null" ] || { echo "FATAL: no successful CI runs found on sysretq0/advan-x1-android-mainline" >&2; exit 1; }
        gh run download "$RUN_ID" --repo sysretq0/advan-x1-android-mainline -n advan-x1-android-mainline-kernel -D "$TMP"
    fi
fi

[ -f "$TARBALL" ] || { echo "FATAL: tarball not found: $TARBALL" >&2; exit 1; }

rm -rf "$DEST"
mkdir -p "$DEST/dtb" "$DEST/vendor_dlkm"
tar -xJf "$TARBALL" -C "$TMP"

cp -f "$TMP/Image.gz" "$DEST/Image.gz"
cp -f "$TMP/Image" "$DEST/Image"
cp -f "$TMP/mt6789-advan-x1.dtb" "$DEST/dtb/mt6789-advan-x1.dtb"
find "$TMP/vendor_dlkm" -maxdepth 1 -name '*.ko' -exec cp -f {} "$DEST/vendor_dlkm/" \; 2>/dev/null || true
cp -f "$TMP/kernelrelease.txt" "$TMP/ack_sha.txt" "$TMP/sha256sums.txt" "$DEST/" 2>/dev/null || true

echo "Staged prebuilt kernel ($(cat "$DEST/kernelrelease.txt" 2>/dev/null || echo unknown)) -> $DEST"
ls -lh "$DEST/Image.gz" "$DEST/dtb/mt6789-advan-x1.dtb"
echo "vendor_dlkm modules: $(find "$DEST/vendor_dlkm" -maxdepth 1 -name '*.ko' | wc -l)"
