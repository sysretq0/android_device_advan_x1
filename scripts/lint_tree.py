#!/usr/bin/env python3
"""Static pre-compilation validator for device/advan/x1_mainline.

Verifies alignment with me-cafebabe-aosp-mainline/android_device_mainline_common
(lineage-24.0) docs, Stage 7 post-bringup discipline, live Advan X1 partition sizes
and boot v4 parameters, fstab integrity, and SEPolicy formatting.
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERRORS: list[str] = []


def err(msg: str) -> None:
    ERRORS.append(msg)
    print(f"ERROR: {msg}", file=sys.stderr)


def check_required_files() -> None:
    required = [
        "AGENTS.md",
        "CLAUDE.md",
        "README.md",
        "Android.bp",
        "AndroidProducts.mk",
        "aosp_x1_mainline.mk",
        "lineage_x1_mainline.mk",
        "BoardConfig.mk",
        "device.mk",
        "board-info.txt",
        "lineage.dependencies",
        "local_manifests/x1_mainline.xml",
        "configs/fstab/Android.bp",
        "configs/fstab/fstab.mt6789",
        "configs/fstab/fstab.mt6789.twin",
        "configs/init/Android.bp",
        "configs/init/init.mt6789.rc",
        "configs/init/ueventd.mt6789.rc",
        "configs/modprobe/Android.bp",
        "configs/modprobe/modules.load.basic",
        "configs/modprobe/modules.load.normal",
        "properties/vendor.prop",
        "sepolicy/vendor/file_contexts",
        "scripts/fetch-kernel.sh",
        "scripts/extract-firmware.sh",
    ]
    for rel in required:
        if not (ROOT / rel).is_file():
            err(f"Missing required file: {rel}")

    if (ROOT / "CLAUDE.md").is_file():
        if (ROOT / "CLAUDE.md").read_text().strip() != "@AGENTS.md":
            err("CLAUDE.md must contain only '@AGENTS.md' per AGENTS_FOR_BRINGUP.md")

    # The minimal image packer is gone on purpose: CI must delegate
    # image construction to the complete Soong build (bootimage
    # vendorbootimage vendorimage vendor_dlkmimage, see
    # .github/workflows/ci.yml), not pack minimal boot/vendor images.
    if (ROOT / "scripts/build-bringup-images.py").is_file():
        err("scripts/build-bringup-images.py must not exist; CI builds the complete Soong image set, not minimal packed images")
    ci_yml = ROOT / ".github/workflows/ci.yml"
    if ci_yml.is_file() and "python3 scripts/build-bringup-images.py" in ci_yml.read_text():
        err(".github/workflows/ci.yml must not invoke build-bringup-images.py; use the complete Soong build instead")


def check_board_and_device_mk() -> None:
    board = (ROOT / "BoardConfig.mk").read_text()
    dev = (ROOT / "device.mk").read_text()

    for label, text, must_have in [
        ("BoardConfig.mk", board, [
            "USES_DEVICE_ADVAN_X1_MAINLINE := true",
            "DEVICE_PATH := device/advan/x1_mainline",
            "include device/mainline/common/BoardConfigMainlineCommon.mk",
            "BOARD_BOOT_HEADER_VERSION := 4",
            "BOARD_KERNEL_BASE := 0x40000000",
            "BOARD_KERNEL_OFFSET := 0x00000000",
            "BOARD_RAMDISK_OFFSET := 0x26f00000",
            "BOARD_DTB_OFFSET := 0x07c80000",
            "BOARD_TAGS_OFFSET := 0x07c80000",
            "BOARD_BOOTIMAGE_PARTITION_SIZE := 67108864",
            "BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 67108864",
            "BOARD_SUPER_PARTITION_SIZE := 19327352832",
            "BOARD_USES_METADATA_PARTITION := true",
            "earlycon=uart8250,mmio32,0x11002000",
            "console=ttyS0,115200n8",
        ]),
        ("device.mk", dev, [
            "DEVICE_PATH := device/advan/x1_mainline",
            "TARGET_GRAPHICS := mesa",
            "TARGET_GRAPHICS_EGL := mesa",
            "TARGET_GRAPHICS_VULKAN := none",
            "TARGET_GRAPHICS_ALLOCATOR_HAL := minigbm-upstream",
            "TARGET_GRAPHICS_COMPOSER_HAL := drm_hwcomposer",
            "$(call inherit-product, device/mainline/common/mainline_common.mk)",
            "PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS := false",
            "modules.load.basic",
            "modules.load.normal",
        ]),
    ]:
        for needle in must_have:
            if needle not in text:
                err(f"{label} missing expected line/token: {needle}")

    # TARGET_INITIAL_BRINGUP was removed 2026-12-04 (Stage 7 start): it must
    # not be assigned again, and the graphics stack must stay explicit in
    # device.mk so a local build matches CI (previously env overrides).
    # (Comments may mention the flag's name; only an assignment is an error.)
    for label, text in [("BoardConfig.mk", board), ("device.mk", dev)]:
        if re.search(r"^\s*TARGET_INITIAL_BRINGUP\s*[?:]?=", text, re.M):
            err(f"{label} must not set TARGET_INITIAL_BRINGUP; bringup mode was removed (Stage 7)")
    if "androidboot.insecure_adb=1" in board:
        err("BoardConfig.mk must not add androidboot.insecure_adb=1; it was a bringup-only bootconfig entry")


def check_fstabs() -> None:
    for rel, meta_dev, data_dev in [
        ("configs/fstab/fstab.mt6789", "/dev/block/by-name/metadata", "/dev/block/by-name/userdata"),
        ("configs/fstab/fstab.mt6789.twin", "/dev/block/by-name/twinmeta", "/dev/block/by-name/twindata"),
    ]:
        text = (ROOT / rel).read_text()
        for needed in ("/system", "/vendor", "/metadata", "/data", meta_dev, data_dev, "first_stage_mount"):
            if needed not in text:
                err(f"{rel} missing required entry/flag: {needed}")


def check_manifest_and_deps() -> None:
    deps = json.loads((ROOT / "lineage.dependencies").read_text())
    if not any(d.get("repository") == "android_device_mainline_common" for d in deps):
        err("lineage.dependencies must include android_device_mainline_common")

    tree = ET.parse(ROOT / "local_manifests" / "x1_mainline.xml")
    paths = {p.attrib["path"] for p in tree.getroot().findall("project")}
    for req in ("device/advan/x1_mainline", "vendor/advan/x1_mainline", "device/mainline/common", "hardware/mainline/common"):
        if req not in paths:
            err(f"local_manifests/x1_mainline.xml missing project path: {req}")

    # Verify layered slim CI manifests parse cleanly and do not overlap or duplicate
    common_xml = ROOT / "local_manifests" / "common_base.xml"
    vendor_xml = ROOT / "local_manifests" / "vendor_hals.xml"
    if not common_xml.is_file() or not vendor_xml.is_file():
        err("Missing layered slim CI manifests: local_manifests/{common_base,vendor_hals}.xml")
    else:
        c_paths = [p.attrib["path"] for p in ET.parse(common_xml).getroot().findall("project")]
        v_paths = [p.attrib["path"] for p in ET.parse(vendor_xml).getroot().findall("project")]
        if len(c_paths) != len(set(c_paths)) or len(v_paths) != len(set(v_paths)):
            err("Duplicate <project path=...> within common_base.xml or vendor_hals.xml")
        overlap = set(c_paths) & set(v_paths)
        if overlap:
            err(f"Overlapping projects between common_base.xml and vendor_hals.xml: {sorted(overlap)}")

    # Verify unified stubs/ directory replaces old doubled recovery_stubs/ + vendor_stubs/
    if (ROOT / "recovery_stubs").exists() or (ROOT / "vendor_stubs").exists():
        err("Legacy doubled stub directories (recovery_stubs/ or vendor_stubs/) must not exist; use stubs/")
    stubs_bp = ROOT / "stubs" / "Android.bp"
    if not stubs_bp.is_file():
        err("Missing unified stubs/Android.bp")
    else:
        mods = re.findall(r'^\s*name:\s*"([^"]+)"', stubs_bp.read_text(), re.M)
        dups = sorted({m for m in mods if mods.count(m) > 1})
        if dups:
            err(f"Duplicate module names in stubs/Android.bp: {dups}")


def check_sepolicy_tabs() -> None:
    fc = ROOT / "sepolicy" / "vendor" / "file_contexts"
    for lineno, line in enumerate(fc.read_text().splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "\t" not in line:
            err(f"sepolicy/vendor/file_contexts:{lineno}: must use tabs between path and context (check_sepolicy.py)")
        if not re.search(r"u:object_r:[a-z0-9_]+:s0$", s):
            err(f"sepolicy/vendor/file_contexts:{lineno}: malformed SELinux context")


def main() -> int:
    check_required_files()
    check_board_and_device_mk()
    check_fstabs()
    check_manifest_and_deps()
    check_sepolicy_tabs()
    if ERRORS:
        print(f"FAILED with {len(ERRORS)} error(s).", file=sys.stderr)
        return 1
    print("lint_tree.py: ALL CHECKS PASSED (Stage 7 mainline/common compliant)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
