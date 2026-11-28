#!/usr/bin/env python3
"""Pre-compilation static validator for android_device_advan_x1 (LineageOS 24 / AOSP 17).

Catches syntax errors, missing files, invalid fstab/init/sepolicy entries,
partition geometry mistakes, and mainline_common option drift in seconds on CI
before spending money/time on a full AOSP build server.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERRORS: list[str] = []
WARNINGS: list[str] = []


def err(msg: str) -> None:
    ERRORS.append(msg)
    print(f"ERROR: {msg}", file=sys.stderr)


def warn(msg: str) -> None:
    WARNINGS.append(msg)
    print(f"WARN:  {msg}")


def check_makefiles() -> None:
    mk_files = sorted(ROOT.glob("*.mk"))
    if not mk_files:
        err("No top-level *.mk files found")
        return

    bc_vars: dict[str, str] = {}
    for mk in mk_files:
        lines = mk.read_text().splitlines()
        for idx, line in enumerate(lines, 1):
            # Trailing whitespace after backslash breaks Kati/Make continuations!
            if re.search(r"\\[ \t]+$", line):
                err(f"{mk.name}:{idx}: trailing whitespace after line-continuation backslash")
            # Catch accidentally glued src:dst entries missing backslash
            if "PRODUCT_COPY_FILES" in line and not line.strip().startswith("#"):
                pass
            m = re.match(r"^\s*([A-Z0-9_]+)\s*[:+?]?=\s*(.+?)\s*$", line)
            if m and mk.name == "BoardConfig.mk":
                bc_vars[m.group(1)] = m.group(2)

        # Verify every PRODUCT_COPY_FILES item has exactly one src:dst separator
        in_copy = False
        for idx, line in enumerate(lines, 1):
            s = line.strip()
            if s.startswith("#") or not s:
                continue
            if s.startswith("PRODUCT_COPY_FILES"):
                in_copy = s.endswith("\\")
                continue
            if in_copy:
                item = s.rstrip("\\").strip()
                if item and item.count(":") != 1:
                    err(f"{mk.name}:{idx}: malformed PRODUCT_COPY_FILES entry (expected src:dst): {item}")
                in_copy = s.endswith("\\")

    # Verify BoardConfig.mk partition & boot header geometry against Advan X1 hardware
    try:
        super_sz = int(bc_vars["BOARD_SUPER_PARTITION_SIZE"], 0)
        main_sz = int(bc_vars["BOARD_MAIN_SIZE"], 0)
        if main_sz >= super_sz:
            err(f"BOARD_MAIN_SIZE ({main_sz}) must be < BOARD_SUPER_PARTITION_SIZE ({super_sz})")
        if super_sz != 9663676416:
            warn(f"BOARD_SUPER_PARTITION_SIZE ({super_sz}) differs from pristine Advan X1 super (9663676416)")
        for k in ("BOARD_BOOTIMAGE_PARTITION_SIZE", "BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE", "BOARD_DTBOIMG_PARTITION_SIZE"):
            v = int(bc_vars[k], 0)
            if v <= 0 or (v % 4096) != 0:
                err(f"{k} ({v}) must be positive and 4 KiB-aligned")
        kbase = int(bc_vars["BOARD_KERNEL_BASE"], 0)
        roff = int(bc_vars["BOARD_RAMDISK_OFFSET"], 0)
        doff = int(bc_vars["BOARD_DTB_OFFSET"], 0)
        if kbase + roff != 0x66F00000:
            err(f"KERNEL_BASE + RAMDISK_OFFSET = 0x{kbase + roff:x} (expected pristine 0x66f00000)")
        if kbase + doff != 0x47C80000:
            err(f"KERNEL_BASE + DTB_OFFSET = 0x{kbase + doff:x} (expected pristine 0x47c80000)")
    except KeyError as e:
        err(f"BoardConfig.mk missing expected variable: {e}")


def check_android_bp() -> set[str]:
    defined_modules: set[str] = set()
    for bp in sorted(ROOT.rglob("Android.bp")):
        text = bp.read_text()
        depth = 0
        for idx, ch in enumerate(text):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth < 0:
                    err(f"{bp.relative_to(ROOT)}: unmatched '}}' at offset {idx}")
                    break
        if depth != 0:
            err(f"{bp.relative_to(ROOT)}: unbalanced braces (depth={depth})")

        for m in re.finditer(r'name\s*:\s*"([^"]+)"', text):
            defined_modules.add(m.group(1))
        for m in re.finditer(r'src\s*:\s*"([^"]+)"', text):
            src_path = bp.parent / m.group(1)
            if not src_path.is_file():
                err(f"{bp.relative_to(ROOT)}: referenced src {m.group(1)!r} does not exist")
        # If ramdisk_available: true, Soong also creates <name>.ramdisk
        for blk in re.findall(r"prebuilt_etc\s*\{[^}]+\}", text, flags=re.S):
            nm = re.search(r'name\s*:\s*"([^"]+)"', blk)
            if nm and re.search(r"ramdisk_available\s*:\s*true", blk):
                defined_modules.add(nm.group(1) + ".ramdisk")

    # Verify local prebuilt modules referenced in device.mk exist in Android.bp
    dev_mk = (ROOT / "device.mk").read_text()
    for local_mod in ("fstab.mt6789", "fstab.mt6789.ramdisk", "fstab.mt6789.twin",
                      "fstab.mt6789.twin.ramdisk", "init.mt6789.rc", "ueventd.mt6789.rc",
                      "modules.load.normal"):
        if local_mod in dev_mk and local_mod not in defined_modules:
            err(f"device.mk references {local_mod!r}, but no Android.bp defines it")
    return defined_modules


def check_fstabs() -> None:
    for fstab in sorted((ROOT / "configs/fstab").glob("fstab.*")):
        seen_mounts: set[str] = set()
        for idx, line in enumerate(fstab.read_text().splitlines(), 1):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            cols = s.split()
            if len(cols) != 5:
                err(f"{fstab.relative_to(ROOT)}:{idx}: expected 5 columns, got {len(cols)}: {s}")
                continue
            src, mnt, fstype, mnt_flags, fs_mgr_flags = cols
            if mnt != "auto" and mnt != "none" and mnt in seen_mounts:
                err(f"{fstab.relative_to(ROOT)}:{idx}: duplicate mount point {mnt}")
            seen_mounts.add(mnt)
            if fstype not in ("ext4", "f2fs", "erofs", "emmc", "swap", "auto", "vfat"):
                err(f"{fstab.relative_to(ROOT)}:{idx}: unexpected fstype {fstype!r}")
        for req in ("/system", "/vendor", "/vendor_dlkm", "/metadata", "/data"):
            if req not in seen_mounts:
                err(f"{fstab.relative_to(ROOT)}: missing required mount point {req}")


def check_init_and_modprobe() -> None:
    init_rc = ROOT / "configs/init/init.mt6789.rc"
    text = init_rc.read_text()
    if "import /vendor/etc/init/hw/init.mainline.rc" not in text:
        err("init.mt6789.rc must import /vendor/etc/init/hw/init.mainline.rc")
    for ref in ("/vendor/etc/fstab.mt6789", "/vendor/etc/modules.load.normal"):
        if ref not in text:
            err(f"init.mt6789.rc missing expected reference to {ref}")

    mods = [
        l.strip()
        for l in (ROOT / "configs/modprobe/modules.load.normal").read_text().splitlines()
        if l.strip() and not l.strip().startswith("#")
    ]
    if not mods:
        err("modules.load.normal is empty")
    for m in mods:
        if not m.endswith(".ko") or "/" in m:
            err(f"modules.load.normal: invalid module name {m!r} (expected basename .ko)")
    # Enforce strict ConnSys dependency order
    connsys_order = [
        "btif_drv.ko",
        "connadp.ko",
        "wmt_drv.ko",
        "wmt_chrdev_wifi.ko",
        "wlan_drv_gen4m_6789.ko",
        "hci_mtk_stp.ko",
    ]
    positions = [mods.index(m) for m in connsys_order if m in mods]
    if len(positions) != len(connsys_order) or positions != sorted(positions):
        err(f"modules.load.normal: ConnSys modules missing or out of dependency order: {connsys_order}")


def check_xml_json_props_sepolicy() -> None:
    # JSON
    for jf in (ROOT / "lineage.dependencies",):
        data = json.loads(jf.read_text())
        if not isinstance(data, list) or not data:
            err(f"{jf.name}: expected non-empty JSON list")

    # XML
    for xf in (
        ROOT / "local_manifests/advan_x1.xml",
        ROOT / "overlays/overlay/frameworks/base/core/res/res/values/config.xml",
    ):
        ET.parse(xf)

    # Properties
    for pf in sorted((ROOT / "properties").glob("*.prop")):
        for idx, line in enumerate(pf.read_text().splitlines(), 1):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if "=" not in s:
                err(f"{pf.relative_to(ROOT)}:{idx}: invalid prop line (no '='): {s}")

    # SELinux file_contexts & genfs_contexts
    ctx_re = re.compile(r"^u:object_r:[a-z0-9_]+:s0$")
    fc = ROOT / "sepolicy/vendor/file_contexts"
    for idx, line in enumerate(fc.read_text().splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) != 2:
            err(f"file_contexts:{idx}: expected 2 columns, got {len(parts)}")
            continue
        try:
            re.compile(parts[0])
        except re.error as e:
            err(f"file_contexts:{idx}: invalid regex {parts[0]!r}: {e}")
        if not ctx_re.match(parts[1]):
            err(f"file_contexts:{idx}: invalid SELinux context {parts[1]!r}")

    gc = ROOT / "sepolicy/vendor/genfs_contexts"
    for idx, line in enumerate(gc.read_text().splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if len(parts) != 4 or parts[0] != "genfscon" or not ctx_re.match(parts[3]):
            err(f"genfs_contexts:{idx}: invalid genfscon entry: {s}")


def check_scripts() -> None:
    for sh in sorted((ROOT / "scripts").glob("*.sh")):
        p = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True)
        if p.returncode != 0:
            err(f"{sh.relative_to(ROOT)}: bash -n failed: {p.stderr.strip()}")


def check_upstream_alignment(online: bool) -> None:
    if not online:
        return
    # 1. Cross-check TARGET_* flags in device.mk against live mainline_common optional/options.mk
    opts_url = "https://raw.githubusercontent.com/me-cafebabe-aosp-mainline/android_device_mainline_common/lineage-24.0/optional/options.mk"
    try:
        opts_txt = urllib.request.urlopen(opts_url, timeout=15).read().decode()
        dev_txt = (ROOT / "device.mk").read_text()
        known_extra = {
            "TARGET_ADVAN_X1_TWIN_STORAGE",
            "TARGET_SCREEN_WIDTH",
            "TARGET_SCREEN_HEIGHT",
            "TARGET_FOLLOWS_LATEST_SHIPPING_API_LEVEL",
            "TARGET_FOLLOWS_LATEST_VINTF_TARGET_LEVEL",
            "TARGET_LIGHT_HAL_SCAN_FOR_BACKLIGHT_DEVICES",
            "TARGET_MEDIA_C2_HAL",
        }
        for m in re.finditer(r"^\s*(TARGET_[A-Z0-9_]+)\s*[:+?]?=", dev_txt, flags=re.M):
            var = m.group(1)
            if var not in opts_txt and var not in known_extra:
                warn(f"device.mk sets {var}, not found in upstream mainline_common optional/options.mk")
    except Exception as e:
        warn(f"Skipping online mainline_common options.mk check: {e}")

    # 2. Cross-check modules.load.normal against advan-x1-android-mainline vendor-dlkm-modules.txt
    kmods_url = "https://raw.githubusercontent.com/sysretq0/advan-x1-android-mainline/main/config/vendor-dlkm-modules.txt"
    try:
        kmods_txt = urllib.request.urlopen(kmods_url, timeout=15).read().decode()
        kernel_kos = {
            Path(l.strip()).name
            for l in kmods_txt.splitlines()
            if l.strip() and not l.strip().startswith("#")
        }
        kernel_kos.update({
            "btif_drv.ko",
            "connadp.ko",
            "wmt_drv.ko",
            "wmt_chrdev_wifi.ko",
            "wlan_drv_gen4m_6789.ko",
            "hci_mtk_stp.ko",
        })
        mods = [
            l.strip()
            for l in (ROOT / "configs/modprobe/modules.load.normal").read_text().splitlines()
            if l.strip() and not l.strip().startswith("#")
        ]
        for m in mods:
            if m not in kernel_kos:
                err(f"modules.load.normal lists {m!r}, which is NOT produced by advan-x1-android-mainline")
    except Exception as e:
        warn(f"Skipping online advan-x1-android-mainline module sync check: {e}")


def main() -> int:
    online = "--online" in sys.argv
    check_makefiles()
    check_android_bp()
    check_fstabs()
    check_init_and_modprobe()
    check_xml_json_props_sepolicy()
    check_scripts()
    check_upstream_alignment(online)
    if ERRORS:
        print(f"\nFAILED: {len(ERRORS)} error(s), {len(WARNINGS)} warning(s)", file=sys.stderr)
        return 1
    print(f"OK: device tree lint passed (0 errors, {len(WARNINGS)} warning(s), online={online})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
