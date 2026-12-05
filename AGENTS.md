# AGENTS.md - device/advan/x1_mainline

Agents must read this file before touching anything in this repository.

Mainline Android device tree for the **Advan X1** (MediaTek MT6789 / Helio G99),
built on top of `device/mainline/common` (`lineage-24.0`).

## Read first

| Task | Read |
|------|------|
| Bringup stages, kernel, boot, init, SELinux | `device/mainline/common/docs/README.md` |
| Kernel patches & roadmap | `advan-x1-android-mainline/docs/BRINGUP_ROADMAP.md` |
| Proven Linux hardware ground truth | `sysretq0/advan-x1-mainline` (`docs/hardware-status.md`) |

## Hard rules

- Follow `device/mainline/common/docs/BRINGUP_OVERVIEW.md` **one stage at a time**.
  Do not add Stage 5–8 HAL overrides, permissions, or firmware before Stage 2–4
  exit criteria are verified on hardware.
- `TARGET_INITIAL_BRINGUP` was removed 2026-12-04 (Stage 7 start):
  the tree now selects Mesa + `drm_hwcomposer` explicitly in `device.mk`
  and mainline/common's mature defaults (SELinux enforcing, audit on,
  suspend on). Do not re-add the bringup flag to dodge a denial or a
  graphics failure — fix the sepolicy / HAL instead. Whether Loki forces
  SELinux permissive anyway is unverified in-tree; check `getenforce`
  on-device after flashing.
- **Bootloader:** Loki is already flashed on `lk_a`. Slot `_a` boots Android boot header v4
  (`boot_a` + `vendor_boot_a`, 64 MiB each, `kaddr=0x40000000`, `raddr=0x66f00000`,
  `dtb_addr=0x47c80000`).
- **Stage scope:** active stage is 6d (SCP RV55 IIO sensors + AW3641E flash LED,
  mainline audio UCM2). Stages 6e/6f were wired in `9ce9b48` and removed in
  `5de1845` (2026-12-04) to keep one stage at a time — do not re-add Wi-Fi/BT,
  modem, media, or NFC wiring ahead of its stage.
- **Dual-boot safety:** Keep `TARGET_ADVAN_X1_TWIN_STORAGE ?= true` during bringup
  so slot `_a` mounts `twinmeta`/`twindata` and never touches stock Android on slot `_b`.
- Do not guess hardware addresses, partition sizes, or firmware names; verify against
  live hardware (`blockdev`, `vendor_boot_a` header, `advan-x1-mainline` DT).
- Do not copy the shared kernel patch table into `README.md`; link to
  `device/mainline/common/docs/KERNEL_PATCHES.md`.
- Keep proprietary firmware blobs out of this tree; stage them only in
  `vendor/advan/x1_mainline` when their Stage 6 subsystem is enabled.
- Run `python3 scripts/lint_tree.py`, `shellcheck scripts/*.sh`, and
  `check_sepolicy.py` before committing.
