#!/vendor/bin/sh
# Kernel-enforced read-only NVRAM + RAM tmpfs overlayfs launcher for ccci_fsd on Android.
set -eu

RUN_ROOT=/mnt/vendor/ccci_fs
LOWER_ROOT="$RUN_ROOT/.lower"
WORK_ROOT="$RUN_ROOT/.overlay"
BOOT_TRIGGER=/sys/bus/platform/devices/d0cf000.modem/boot
CCCI_FSD_BIN=/vendor/bin/ccci_fsd
CCCI_RPCD_BIN=/vendor/bin/ccci_rpcd
RPCD_READY="$RUN_ROOT/.rpcd_ready"

log() {
    echo "[ccci-fsd-launch] $*" >/dev/kmsg || echo "[ccci-fsd-launch] $*"
}

die() {
    echo "[ccci-fsd-launch] FATAL: $*" >/dev/kmsg || echo "[ccci-fsd-launch] FATAL: $*" >&2
    exit 1
}

is_mounted() {
    grep -q " $1 " /proc/mounts 2>/dev/null
}

lock_ro_part() {
    local label="$1"
    local dev="/dev/block/by-name/$label"
    local tries=0
    while [ ! -b "$dev" ] && [ "$tries" -lt 50 ]; do
        sleep 0.1
        tries=$((tries + 1))
    done
    [ -b "$dev" ] || die "missing partition $dev"
    local real_dev
    real_dev="$(readlink -f "$dev")"
    blockdev --setro "$real_dev" || die "blockdev --setro failed on $label ($real_dev)"
    local ro_val
    ro_val="$(blockdev --getro "$real_dev")"
    [ "$ro_val" = "1" ] || die "blockdev --getro != 1 on $label ($real_dev, got '$ro_val')"
}

mount_ro_ext4() {
    local label="$1"
    local mnt="$LOWER_ROOT/$label"
    local dev="/dev/block/by-name/$label"
    mkdir -p "$mnt"
    if is_mounted "$mnt"; then
        umount "$mnt" || die "failed to unmount stale $mnt"
    fi
    mount -t ext4 -o ro,noload,nosuid,nodev,noexec "$dev" "$mnt" \
        || die "read-only ext4 mount failed for $label ($dev)"
}

setup_overlay() {
    local drive="$1"
    local lower_sub="$2"
    local target="$RUN_ROOT/$drive"
    local upper="$WORK_ROOT/$drive/upper"
    local work="$WORK_ROOT/$drive/work"
    [ -d "$lower_sub" ] || die "missing lower directory $lower_sub for drive $drive:"
    mkdir -p "$target" "$upper" "$work"
    if is_mounted "$target"; then
        umount "$target" || die "failed to unmount stale overlay $target"
    fi
    mount -t overlay overlay \
        -o "lowerdir=$lower_sub,upperdir=$upper,workdir=$work" \
        "$target" \
        || die "overlayfs mount failed for drive $drive: ($lower_sub)"
}

[ -c /dev/ccci_fs ] || die "/dev/ccci_fs not present"
[ -c /dev/ccci_rpc ] || die "/dev/ccci_rpc not present"
[ -x "$CCCI_FSD_BIN" ] || die "$CCCI_FSD_BIN not executable"
[ -x "$CCCI_RPCD_BIN" ] || die "$CCCI_RPCD_BIN not executable"
[ -w "$BOOT_TRIGGER" ] || die "modem boot trigger $BOOT_TRIGGER not writable"

for part in nvram nvdata nvcfg protect1 protect2 md1img_a md1img_b; do
    lock_ro_part "$part"
done

mkdir -p "$RUN_ROOT"
if ! is_mounted "$RUN_ROOT"; then
    mount -t tmpfs -o mode=0755,size=32M tmpfs "$RUN_ROOT" \
        || die "tmpfs mount failed at $RUN_ROOT"
fi
mkdir -p "$LOWER_ROOT" "$WORK_ROOT"

for part in nvdata nvcfg protect1 protect2; do
    mount_ro_ext4 "$part"
done

setup_overlay Z "$LOWER_ROOT/nvdata/md"
setup_overlay X "$LOWER_ROOT/protect1/md"
setup_overlay Y "$LOWER_ROOT/protect2/md"
setup_overlay V "$LOWER_ROOT/nvdata/md_cmn"
setup_overlay S "$LOWER_ROOT/nvcfg"

mkdir -p "$RUN_ROOT/U" "$RUN_ROOT/Q" "$RUN_ROOT/W" "$RUN_ROOT/T" "$RUN_ROOT/R"
chmod 0555 "$RUN_ROOT/W" "$RUN_ROOT/T" "$RUN_ROOT/R"

rm -f "$RPCD_READY"
MD1IMG_PART=/dev/block/by-name/md1img_b
[ -b "$MD1IMG_PART" ] || MD1IMG_PART=/dev/block/by-name/md1img_a
"$CCCI_RPCD_BIN" --dev /dev/ccci_rpc --md1img "$MD1IMG_PART" --ready-file "$RPCD_READY" &
RPCD_PID=$!
tries=0
while [ ! -f "$RPCD_READY" ] && [ "$tries" -lt 50 ]; do
    kill -0 "$RPCD_PID" 2>/dev/null || die "ccci_rpcd exited early"
    sleep 0.1
    tries=$((tries + 1))
done
[ -f "$RPCD_READY" ] || die "ccci_rpcd readiness timeout"

log "all 10 drives + ccci_rpcd (pid=$RPCD_PID) ready; starting ccci_fsd"
exec "$CCCI_FSD_BIN" \
    --dev /dev/ccci_fs \
    --root "$RUN_ROOT" \
    --boot-trigger "$BOOT_TRIGGER"
