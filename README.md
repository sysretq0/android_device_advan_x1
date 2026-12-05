# Android device tree for Advan X1 running mainline kernel

**TL;DR:** Clean staged LineageOS 24 / AOSP 17 mainline bringup tree for the
Advan X1 (MediaTek MT6789 / Helio G99) on top of `device/mainline/common`,
paired with `sysretq0/advan-x1-android-mainline`.

## Status

Active bringup stage: **Stage 6d (SCP RV55 IIO sensorhub + AW3641E flash LED,
mainline audio UCM2) & AOSP/LineageOS 24 Recovery, with Stage 7 started** —
`TARGET_INITIAL_BRINGUP` was removed 2026-12-04 and the graphics stack is now
Mesa + `drm_hwcomposer` set explicitly in `device.mk`.

> **Stage 6d scope (2026-12-04):** commit `9ce9b48` wired Stages 6c–6f
> (mainline ALSA UCM2 audio, CONNSYS Wi-Fi/BT, CCCI modem daemons/HALs).
> Six minutes later, commit `5de1845` synced the tree strictly to Stage 6d
> (IIO sensors + mainline audio UCM2), removing the Wi-Fi/BT and modem
> wiring, per the one-stage-at-a-time rule. Stages 6e/6f are therefore
> **pending, not done** — to be re-wired stage by stage. The kernel side
> did the same revert the same day (`91e0202` → `48fff93`, 12 min apart).

| Feature | Works | Notes |
|---------|-------|-------|
| Skeleton (`lunch` / CI) | yes | Stage 1 passed |
| Kernel boot + UART0 / ramoops | yes | Stage 2 passed on live slot `_a` (8 CPUs, GICv3, clocks, pinctrl, WDT, `ttyS0`, 31 EMI-MPU carveouts, `ramoops@48090000`) |
| SCPSYS + PMIC + UFS + init | yes (hw) | Stage 3 hardware passed on live slot `_a` (`mtk-power-controller`, `pwrap`, `mt6366`, `rtc0`, `mtk-pmic-keys`, `11270000.ufshci` `sda`/`sdb`/`sdc` + 68 GPT partitions) |
| Shell + early adbd (MUSB) | yes (hw) | Stage 4 hardware passed on live slot `_a` (`imp_iic_wrap`, `i2c5`, `rt1711h 0-004e`, `u2phy0`, `musb-hdrc` dual-role + ConfigFS FFS) |
| Display (`mediatek-drm`) | yes (hw) | Stage 5a passed on live slot `_a` (all 10 DDP components, `icnl9922c`, `disp_pwm0`, `tps65132`, `fb0`) |
| GPU (`panfrost` Mali-G57 MC2) | yes (hw) | Stage 5b passed on live slot `_a` (`13000000.gpu` id `0x9093`, `mfgcfg`, DRM minor 0) |
| Touch / Keys / Haptics / Recovery | yes (hw) | Stage 6a passed (hw) — SPI0 + Chipone ICNL9922C touch + MT6779 keypad + vibrator; AOSP/LineageOS 24 recovery (`bootimage` + `vendorbootimage`) |
| Power & thermal | yes (hw) | Stage 6b passed (hw); boot control + thermal HALs enabled from mainline/common (`6cb2c27`, 2026-12-04) |
| Audio | wip | Stage 6c kernel passed — MT6789 AFE + MT6366 + FS1599 + ACCDET; device wires mainline ALSA UCM2 (`mt6789-mt6366`, no BT audio provider yet) + `mainline_audio` internal_effects; HAL wiring in progress |
| Sensors / Flash LED | wip | Stage 6d active (ported) — SCP RV55 IIO sensorhub + AW3641E; `device.mk` declares 5 sensor permission XMLs (accelerometer, compass, gyroscope, light, proximity) + mainline sensors HAL (`5de1845`, 2026-12-04); exit criterion (`sensors-hal_mainline` reports 5 IIO sensors) not yet claimed verified |
| Wi-Fi / BT | no | Stage 6e pending — wired in `9ce9b48`, removed in `5de1845` to keep Stage 6d scope; to be re-wired in Stage 6e |
| Modem / Media / NFC | no | Stage 6f pending — wired in `9ce9b48`, removed in `5de1845` to keep Stage 6d scope; to be re-wired in Stage 6f |
| SELinux enforcing | wip | Stage 7 in progress: bringup flag removed 2026-12-04, Mesa + `drm_hwcomposer` selected in-tree; enforcing to be verified on-device (`getenforce` — the claim that Loki forces permissive is unverified in-tree) |

## Before flashing the Android build

1. **Loki** (`advan_x1_v5` baseline: `mainline_android` DTB shim + EL3 SMC/FWMP/SPMT + EL2 Stage-2 MMIO & persistent `LKCN` @ `0xD03E0000` + `FORCE PMSG LOG` in `RKP_NS`) is flashed on `lk_a` with stock `dtbo_a` intact.
2. Back up `boot_a` and `vendor_boot_a` before flashing slot `_a`.
3. Keep `TARGET_ADVAN_X1_TWIN_STORAGE=true` (default during bringup) so slot `_a`
   mounts `twinmeta` + `twindata` and leaves stock Android on slot `_b` untouched.
4. Keep Loki telemetry armed via `/usr/local/bin/loki` (`sudo /usr/local/bin/loki status`,
   `loki config hyp --mode persistent --console`, `loki config pmsg --mode persistent`) and harvest
   full post-boot logs across warm reboots via `sudo /usr/local/bin/loki collect --out <dir>`
   (or `loki console` / `loki pmsg` / `loki smc dump` / `loki mmio`).

## Additional repositories required to build

| Path | Source |
|------|--------|
| `device/advan/x1_mainline` | `https://github.com/sysretq0/android_device_advan_x1` (branch: `main`) |
| `vendor/advan/x1_mainline` | `https://github.com/sysretq0/android_vendor_advan_x1` (branch: `main`) |
| `device/mainline/common` | `https://github.com/me-cafebabe-aosp-mainline/android_device_mainline_common` (branch: `lineage-24.0`) |
| Kernel prebuilt / patches | `https://github.com/sysretq0/advan-x1-android-mainline` (branch: `main`, rolling release `ci-bringup`) |

## Kernel

Uses AOSP `kernel/common` (`android-mainline`, pinned `1836b19cdc0abf9c00fae4dd1004b81cc0e0212f`,
Linux 7.3.0) with `gki_defconfig` + `config/advan-x1-bringup.configfrag`.
No shared out-of-tree Android kernel patches are required (ACK baseline; see
`device/mainline/common/docs/KERNEL_PATCHES.md`).

Device-specific patch queue and per-stage roadmap:
`sysretq0/advan-x1-android-mainline/docs/BRINGUP_ROADMAP.md`.
The patch queue is now 93 patches at Stage 6d (SCP RV55 sensorhub +
AW3641E flash LED); Stages 6e/6f were ported and then reverted on
2026-12-04 (see the Stage 6d scope note above).

## Build

### Complete CI images (kernel + vendor + boot + vendor_boot)

GitHub Actions (`.github/workflows/ci.yml`) fetches the rolling `ci-bringup`
kernel from `sysretq0/advan-x1-android-mainline`, validates the tree, and
builds the complete Soong image set — `bootimage vendorbootimage
vendorimage vendor_dlkmimage` — via the same slim AOSP environment used
by `aosp-recovery-build.yml` and `aosp-vendor-oss-build.yml`. It does
not pack minimal images: the vendor_boot ramdisk is verified to contain
the recovery binaries and fstab, and vendor.img is spot-checked for the
HALs. Recovery now carries the same OP-TEE stack as vendor
(tee-supplicant, KeyMint, Gatekeeper, libteec, both TAs, started by
`init.recovery.mt6789.rc`), and AVB is configured with explicit
chained vbmeta_system / vbmeta_vendor keys in `BoardConfig.mk`
(no recovery partition, so recovery resources are verified via the
vendor_boot AVB chain). After flashing slot `_a` on-device, run
`avb-reseal.py reseal --slot a --partitions boot,vendor_boot,dtbo,
vendor,vendor_dlkm` (android-mainline-bringup skill) so the rebuilt
dm-verity hashtrees and re-signed vbmeta match the new images.
The old minimal packer (`scripts/build-bringup-images.py`,
empty boot ramdisk, fstab-only vendor ramdisk, 32 MiB vendor.img /
16 MiB vendor_dlkm.img) was removed.

### Full LineageOS 24 / AOSP 17 tree build

    cp device/advan/x1_mainline/local_manifests/x1_mainline.xml .repo/local_manifests/
    repo sync -c --no-clone-bundle --no-tags -j$(nproc)
    ./device/advan/x1_mainline/scripts/fetch-kernel.sh
    breakfast x1_mainline
    m bootimage vendorbootimage vendorimage vendor_dlkmimage

## Check

- [ ] `python3 scripts/lint_tree.py` passes
- [ ] `shellcheck scripts/*.sh` passes
- [ ] GitHub Actions `CI Bringup (Lint & Complete Boot/Vendor Images)` produces Soong-built `boot.img`, `vendor_boot.img`, `vendor.img`, and `vendor_dlkm.img`, with the recovery ramdisk verified
