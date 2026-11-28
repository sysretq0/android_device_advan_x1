# Advan X1 (MT6789 / Helio G99) — LineageOS 24 / AOSP 17 Mainline Device Tree

Clean pure-mainline Android 17 / LineageOS 24 device tree for the **Advan X1** (MediaTek MT6789 / Helio G99), inheriting [`me-cafebabe-aosp-mainline/android_device_mainline_common`](https://github.com/me-cafebabe-aosp-mainline/android_device_mainline_common/tree/lineage-24.0) and paired with [`sysretq0/advan-x1-android-mainline`](https://github.com/sysretq0/advan-x1-android-mainline) (`android-mainline` + Rust Binder + MT6789 patch series).

Zero proprietary MediaTek Android HALs or 5.10 vendor `.ko` modules are used.

## Hardware & HAL Stack

| Subsystem | Kernel Driver (`advan-x1-android-mainline`) | Mainline HAL (`device/mainline/common`) |
|---|---|---|
| Display | `mediatek-drm` DDP + DSI + DSC 1.1 (`panel-chipone-icnl9922c` 1080×2460 120 Hz) | `drm_hwcomposer` (`drmfb-composer` during bring-up) |
| GPU | Arm Mali-G57 MC2 (`panfrost`) | Mesa `panfrost` (GLES 3.2) + `panvk` (Vulkan 1.3) + `gralloc_gbm_mesa` |
| Input | `chipone_icnl9922c` SPI touch + PMIC/KPD keys | Native Android `InputReader` |
| Audio | MT6789 AFE + MT6366 + FS1599 + ACCDET | `audio-hal_mainline` |
| Sensors | SCP RV55 IIO sensorhub | `sensors-hal_mainline` (IIO) |
| Haptics / Light / Health | `regulator-haptic` / `pwm-mtk-disp` / `cw2217` + `bq25890` | `vibrator-hal_mainline` / `light-hal_lineage` / `health-hal_default-aidl` |
| USB-C | MUSB dual-role + RT1711H TCPC + ConfigFS FFS | `usb-gadget-hal_mainline` + `usb-init-script_mainline` |
| Wi-Fi / BT | Out-of-tree MT6789 ConnSys (`wlan_drv_gen4m_6789`, `hci_mtk_stp`) | `wpa_supplicant_8` (`apex-aosp`) / `bluetooth-hal_default-aidl` |
| Media | `mtk_jpeg` + `mtk-vdec-mt6789` (V4L2 stateless H.264) | `media-c2-hal_ffmpeg` (SW baseline; `v4l2_codec2` optional) |

## Quick Build Setup (LineageOS 24 / AOSP 17)

1. **Sync LineageOS 24 + mainline local manifest:**
   ```bash
   cp device/advan/x1/local_manifests/advan_x1.xml .repo/local_manifests/
   repo sync -c --no-clone-bundle --no-tags -j$(nproc)
   ```

2. **Stage prebuilt kernel (`Image.gz`, `mt6789-advan-x1.dtb`, `vendor_dlkm/*.ko`):**
   ```bash
   ./device/advan/x1/scripts/fetch-kernel.sh
   # or from a local tarball:
   ./device/advan/x1/scripts/fetch-kernel.sh /path/to/advan-x1-aosp-kernel.tar.xz
   ```

3. **Extract the 14 pristine hardware firmware blobs** (ConnSys Wi-Fi/BT/WMT, `fs1599.fsm`, `remoteproc_scp`, `st21nfc_fw7.bin`) from a pristine Advan X1 `vendor.img`:
   ```bash
   ./device/advan/x1/scripts/extract-firmware.sh /path/to/pristine/vendor.img
   ```

4. **Build:**
   - **Stage 1–4 initial bring-up** (early `adbd`, root console, `swiftshader`, permissive SELinux, isolated `twinmeta`/`twindata` on slot `_a`):
     ```bash
     source build/envsetup.sh
     lunch lineage_advan_x1-userdebug
     TARGET_INITIAL_BRINGUP=true TARGET_ADVAN_X1_TWIN_STORAGE=true \
       m bootimage vendorbootimage vendorimage vendor_dlkmimage systemimage systemextimage productimage
     ```
   - **Full Mesa Panfrost/PanVK build** (default `metadata`/`userdata` or add `TARGET_ADVAN_X1_TWIN_STORAGE=true` for dual-boot):
     ```bash
     source build/envsetup.sh
     lunch lineage_advan_x1-userdebug
     m
     ```

## Dual-Boot Safe Storage Toggle

- Default (`TARGET_ADVAN_X1_TWIN_STORAGE=false`): uses pristine `metadata` + `userdata` partitions (`configs/fstab/fstab.mt6789`).
- Dual-boot testing (`TARGET_ADVAN_X1_TWIN_STORAGE=true`): installs `configs/fstab/fstab.mt6789.twin` as `fstab.mt6789`, mounting `twinmeta` + `twindata` so testing on slot `_a` cannot touch stock Android on slot `_b`.
