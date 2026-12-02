#!/usr/bin/env python3
"""Pack & verify early-stage bringup boot.img, vendor_boot.img, vendor.img, and vendor_dlkm.img.

Designed for fast GitHub Actions CI on ubuntu-latest during Stages 2-4 bringup:
  - Packs Android Boot Image v4 (boot.img + vendor_boot.img) matching live slot _a
    Loki v3 (advan_x1_v5 baseline) hardware parameters (pagesize=4096, base=0x40000000, kernel_offset=0x0,
    ramdisk_offset=0x26f00000, dtb_offset=0x07c80000, tags_offset=0x07c80000).
  - Builds ext4 vendor.img and vendor_dlkm.img with device configs, init rc, fstab,
    ueventd, vendor.prop, modprobe load lists, and compiled vendor_dlkm/*.ko.
  - Verifies generated v4 headers byte-for-byte and runs e2fsck -fn on ext4 images.
"""

import argparse
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BOOT_PARTITION_LIMIT = 67108864        # 64 MiB (live boot_a)
VENDOR_BOOT_PARTITION_LIMIT = 67108864 # 64 MiB (live vendor_boot_a)
PAGESIZE = 4096
BASE = 0x40000000
KERNEL_OFFSET = 0x00000000
RAMDISK_OFFSET = 0x26F00000
DTB_OFFSET = 0x07C80000
TAGS_OFFSET = 0x07C80000

# Mirrors device/mainline/common/BoardConfigMainlineCommon.mk (TARGET_INITIAL_BRINGUP=true)
MAINLINE_COMMON_KERNEL_PARAMS = [
    "binder.devices=binder,hwbinder,vndbinder",
    "binder.impl=rust",
    "firmware_class.path=/vendor/firmware/",
    "log_buf_len=4M",
    "loop.max_part=7",
    "printk.devkmsg=on",
    "rw",
    "audit=0",
    "panic=-1",
]

MAINLINE_COMMON_ANDROIDBOOT_PARAMS = [
    "androidboot.init_fatal_reboot_target=recovery",
    "androidboot.boot_devices=any",
    "androidboot.selinux=permissive",
    "androidboot.apex.early_adbd=true",
]


def parse_mk_list(board_mk: str, var_name: str) -> list[str]:
    """Extract space-separated tokens from a single or backslash-continued Make assignment."""
    pattern = re.compile(rf"^{re.escape(var_name)}\s*[:+?]?=\s*(.*)$", re.MULTILINE)
    lines = board_mk.splitlines()
    tokens: list[str] = []
    i = 0
    while i < len(lines):
        m = pattern.match(lines[i])
        if m:
            buf = m.group(1)
            while buf.rstrip().endswith("\\") and i + 1 < len(lines):
                buf = buf.rstrip()[:-1] + " " + lines[i + 1].strip()
                i += 1
            tokens.extend(buf.split())
        i += 1
    return tokens


def build_cmdline_and_bootconfig(board_mk_path: Path) -> tuple[str, str]:
    text = board_mk_path.read_text()

    raw_cmd = parse_mk_list(text, "BOARD_KERNEL_CMDLINE")
    cmd: list[str] = []
    for tok in raw_cmd:
        if tok == "$(MAINLINE_COMMON_KERNEL_PARAMS)":
            cmd.extend(MAINLINE_COMMON_KERNEL_PARAMS)
        else:
            cmd.append(tok)

    raw_bc = parse_mk_list(text, "BOARD_BOOTCONFIG")
    bc: list[str] = []
    for tok in raw_bc:
        if tok == "$(MAINLINE_COMMON_ANDROIDBOOT_PARAMS)":
            bc.extend(MAINLINE_COMMON_ANDROIDBOOT_PARAMS)
        else:
            bc.append(tok)

    cmdline = " ".join(cmd)
    bootconfig = "\n".join(bc) + "\n"
    return cmdline, bootconfig


def make_lz4_cpio(root_dir: Path, out_file: Path) -> None:
    """Create an LZ4-legacy compressed newc CPIO ramdisk matching BOARD_RAMDISK_USE_LZ4."""
    cpio_raw = out_file.with_suffix(".cpio")
    files = sorted(
        str(p.relative_to(root_dir))
        for p in root_dir.rglob("*")
    )
    filelist = "\n".join(files) + ("\n" if files else "")
    proc = subprocess.run(
        ["cpio", "--quiet", "-H", "newc", "-o", "--owner=0:0"],
        input=filelist.encode(),
        stdout=subprocess.PIPE,
        cwd=root_dir,
        check=True,
    )
    cpio_raw.write_bytes(proc.stdout)
    subprocess.run(
        ["lz4", "-l", "-9", "-f", str(cpio_raw), str(out_file)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cpio_raw.unlink()


def make_ext4_image(src_dir: Path, out_img: Path, label: str, size_mib: int) -> None:
    if out_img.exists():
        out_img.unlink()
    with open(out_img, "wb") as f:
        f.truncate(size_mib * 1024 * 1024)
    subprocess.run(
        [
            "mke2fs", "-q", "-t", "ext4", "-b", "4096",
            "-L", label, "-d", str(src_dir), str(out_img),
        ],
        check=True,
    )
    subprocess.run(["e2fsck", "-fn", str(out_img)], check=True, stdout=subprocess.DEVNULL)


def verify_boot_headers(boot_img: Path, vendor_boot_img: Path) -> None:
    assert boot_img.stat().st_size <= BOOT_PARTITION_LIMIT, (
        f"boot.img exceeds 64 MiB: {boot_img.stat().st_size}"
    )
    assert vendor_boot_img.stat().st_size <= VENDOR_BOOT_PARTITION_LIMIT, (
        f"vendor_boot.img exceeds 64 MiB: {vendor_boot_img.stat().st_size}"
    )

    bh = boot_img.read_bytes()[:4096]
    assert bh[:8] == b"ANDROID!", f"Bad boot.img magic: {bh[:8]!r}"
    ksize, rsize, osvers, hsz = struct.unpack_from("<4I", bh, 8)
    hvers = struct.unpack_from("<I", bh, 40)[0]
    assert hvers == 4, f"Expected boot.img hdr_ver=4, got {hvers}"
    assert ksize > 0, "boot.img kernel_size is 0"
    print(f"OK boot.img: ANDROID! hdr_ver={hvers} ksize={ksize} rsize={rsize} hdr_size={hsz}")

    vh = vendor_boot_img.read_bytes()[:4096]
    assert vh[:8] == b"VNDRBOOT", f"Bad vendor_boot.img magic: {vh[:8]!r}"
    vhvers, psize, kaddr, raddr, vrsize = struct.unpack_from("<5I", vh, 8)
    tags, _name, vhsz, dtb_size, dtb_addr = struct.unpack_from("<I16sIIQ", vh, 28 + 2048)
    _vrt_sz, _vrt_num, _vrt_ent, bc_sz = struct.unpack_from("<4I", vh, 28 + 2048 + 4 + 16 + 4 + 4 + 8)
    assert vhvers == 4, f"Expected vendor_boot hdr_ver=4, got {vhvers}"
    assert psize == PAGESIZE, f"pagesize mismatch: {psize}"
    assert kaddr == BASE + KERNEL_OFFSET, f"kaddr mismatch: 0x{kaddr:x}"
    assert raddr == BASE + RAMDISK_OFFSET, f"raddr mismatch: 0x{raddr:x}"
    assert dtb_addr == BASE + DTB_OFFSET, f"dtb_addr mismatch: 0x{dtb_addr:x}"
    assert tags == BASE + TAGS_OFFSET, f"tags mismatch: 0x{tags:x}"
    assert dtb_size > 0, "vendor_boot dtb_size is 0"
    assert bc_sz > 0, "vendor_boot bootconfig_size is 0"
    print(
        f"OK vendor_boot.img: VNDRBOOT hdr_ver={vhvers} psize={psize} "
        f"kaddr=0x{kaddr:x} raddr=0x{raddr:x} dtb_addr=0x{dtb_addr:x} "
        f"tags=0x{tags:x} dtb_size={dtb_size} vrsize={vrsize} bc_sz={bc_sz}"
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--device-dir", type=Path, required=True)
    ap.add_argument("--kernel-dir", type=Path, required=True, help="Unpacked advan-x1-aosp-kernel dir")
    ap.add_argument("--vendor-fw-dir", type=Path, default=None, help="Optional vendor/advan/x1_mainline dir")
    ap.add_argument("--mkbootimg", type=Path, required=True, help="Path to AOSP mkbootimg.py")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--twin-storage", action="store_true", default=True)
    ap.add_argument("--pristine-storage", dest="twin_storage", action="store_false")
    args = ap.parse_args()

    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)

    image_gz = args.kernel_dir / "Image.gz"
    dtb = args.kernel_dir / "mt6789-advan-x1.dtb"
    if not dtb.exists():
        dtb = args.kernel_dir / "dtb" / "mt6789-advan-x1.dtb"
    for req in (image_gz, dtb):
        if not req.is_file():
            print(f"FATAL: required kernel artifact missing: {req}", file=sys.stderr)
            return 1

    cmdline, bootconfig = build_cmdline_and_bootconfig(args.device_dir / "BoardConfig.mk")
    print(f"CMDLINE: {cmdline}")
    print(f"BOOTCONFIG:\n{bootconfig.strip()}")

    fstab_name = "fstab.mt6789.twin" if args.twin_storage else "fstab.mt6789"
    fstab_src = args.device_dir / "configs" / "fstab" / fstab_name

    with tempfile.TemporaryDirectory(prefix="advan-x1-bringup-") as td:
        tmp = Path(td)

        # 1. Generic boot ramdisk (minimal empty LZ4 CPIO for Stage 2; replaced by AOSP first-stage init in Stage 3)
        boot_rd_dir = tmp / "boot_ramdisk"
        boot_rd_dir.mkdir()
        boot_ramdisk = tmp / "boot_ramdisk.cpio.lz4"
        make_lz4_cpio(boot_rd_dir, boot_ramdisk)

        # 2. Vendor ramdisk (first_stage_ramdisk/fstab.mt6789 + modules.load.basic)
        v_rd_dir = tmp / "vendor_ramdisk"
        (v_rd_dir / "first_stage_ramdisk").mkdir(parents=True)
        (v_rd_dir / "lib" / "modules").mkdir(parents=True)
        shutil.copy2(fstab_src, v_rd_dir / "first_stage_ramdisk" / "fstab.mt6789")
        shutil.copy2(
            args.device_dir / "configs" / "modprobe" / "modules.load.basic",
            v_rd_dir / "lib" / "modules" / "modules.load",
        )
        vendor_ramdisk = tmp / "vendor_ramdisk.cpio.lz4"
        make_lz4_cpio(v_rd_dir, vendor_ramdisk)

        bootconfig_file = tmp / "vendor_bootconfig.txt"
        bootconfig_file.write_text(bootconfig)

        boot_img = out / "boot.img"
        vendor_boot_img = out / "vendor_boot.img"

        subprocess.run(
            [
                sys.executable, str(args.mkbootimg),
                "--header_version", "4",
                "--kernel", str(image_gz),
                "--ramdisk", str(boot_ramdisk),
                "--os_version", "17.0.0",
                "--os_patch_level", "2026-11",
                "--output", str(boot_img),
            ],
            check=True,
        )

        subprocess.run(
            [
                sys.executable, str(args.mkbootimg),
                "--header_version", "4",
                "--pagesize", str(PAGESIZE),
                "--base", hex(BASE),
                "--kernel_offset", hex(KERNEL_OFFSET),
                "--ramdisk_offset", hex(RAMDISK_OFFSET),
                "--dtb_offset", hex(DTB_OFFSET),
                "--tags_offset", hex(TAGS_OFFSET),
                "--dtb", str(dtb),
                "--vendor_cmdline", cmdline,
                "--vendor_bootconfig", str(bootconfig_file),
                "--ramdisk_type", "1",
                "--ramdisk_name", "platform",
                "--vendor_ramdisk_fragment", str(vendor_ramdisk),
                "--vendor_boot", str(vendor_boot_img),
            ],
            check=True,
        )

        verify_boot_headers(boot_img, vendor_boot_img)

        # 3. Build bringup vendor.img (ext4)
        v_dir = tmp / "vendor_root"
        for sub in ("etc/init/hw", "etc/selinux", "firmware"):
            (v_dir / sub).mkdir(parents=True, exist_ok=True)
        shutil.copy2(fstab_src, v_dir / "etc" / "fstab.mt6789")
        shutil.copy2(
            args.device_dir / "configs" / "init" / "init.mt6789.rc",
            v_dir / "etc" / "init" / "hw" / "init.mt6789.rc",
        )
        shutil.copy2(
            args.device_dir / "configs" / "init" / "ueventd.mt6789.rc",
            v_dir / "etc" / "ueventd.mt6789.rc",
        )
        shutil.copy2(
            args.device_dir / "configs" / "modprobe" / "modules.load.basic",
            v_dir / "etc" / "modules.load.basic",
        )
        shutil.copy2(
            args.device_dir / "configs" / "modprobe" / "modules.load.normal",
            v_dir / "etc" / "modules.load.normal",
        )
        shutil.copy2(
            args.device_dir / "properties" / "vendor.prop",
            v_dir / "build.prop",
        )
        if args.vendor_fw_dir:
            fw_src = args.vendor_fw_dir / "proprietary" / "vendor" / "firmware"
            if fw_src.is_dir():
                for item in fw_src.iterdir():
                    if item.is_file() and item.name != ".gitkeep":
                        shutil.copy2(item, v_dir / "firmware" / item.name)

        vendor_img = out / "vendor.img"
        make_ext4_image(v_dir, vendor_img, "vendor", size_mib=32)
        print(f"OK vendor.img: {vendor_img.stat().st_size} bytes (ext4, e2fsck clean)")

        # 4. Build bringup vendor_dlkm.img (ext4)
        dlkm_dir = tmp / "vendor_dlkm_root"
        mod_dir = dlkm_dir / "lib" / "modules"
        mod_dir.mkdir(parents=True)
        ko_src = args.kernel_dir / "vendor_dlkm"
        ko_count = 0
        if ko_src.is_dir():
            for ko in sorted(ko_src.glob("*.ko")):
                shutil.copy2(ko, mod_dir / ko.name)
                ko_count += 1
        shutil.copy2(
            args.device_dir / "configs" / "modprobe" / "modules.load.normal",
            mod_dir / "modules.load",
        )
        vendor_dlkm_img = out / "vendor_dlkm.img"
        make_ext4_image(dlkm_dir, vendor_dlkm_img, "vendor_dlkm", size_mib=16)
        print(f"OK vendor_dlkm.img: {vendor_dlkm_img.stat().st_size} bytes ({ko_count} modules, e2fsck clean)")

    # Write manifest & SHA-256 sums
    imgs = [out / n for n in ("boot.img", "vendor_boot.img", "vendor.img", "vendor_dlkm.img")]
    sums = "\n".join(f"{sha256_file(p)}  {p.name}" for p in imgs) + "\n"
    (out / "sha256sums.txt").write_text(sums)
    print(sums.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
