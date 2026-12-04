#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

USES_DEVICE_ADVAN_X1_MAINLINE := true

DEVICE_PATH := device/advan/x1_mainline

# Bringup mode removed 2026-12-04 (Stage 7 start, see device.mk):
# TARGET_INITIAL_BRINGUP is gone, so mainline/common no longer sets
# audit=0, panic=-1, permissive SELinux, boot_devices=any, root console,
# early_adbd, swiftshader + drmfb-composer, cuttlefish health, or
# suspend disabled. SELinux enforcing is the goal; verify it on-device
# (`getenforce`) — no in-tree evidence says Loki forces permissive.

# Prebuilt kernel (staged from sysretq0/advan-x1-android-mainline ci-bringup)
TARGET_PREBUILT_KERNEL ?= $(DEVICE_PATH)/prebuilt-kernel/Image.gz
TARGET_KERNEL_MIXED_MODE ?= false

# Hardware-backed security (OSS OP-TEE KeyMint V4 + Gatekeeper V1)
TARGET_SUPPORTS_HARDWARE_BACKED_SECURITY := true

# HALs from device/mainline/common optional/ (defined here, before the
# common BoardConfig include, so the common board.mk/product.mk pick
# them up):
# - Boot control: default (BCB backend). Loki handles A/B slots the
#   same way as the Android Bootloader Control Block, so the default
#   BCB-backed HAL applies (android.hardware.boot-service.default_recovery).
# - Thermal: linaro-libpm (android.hardware.thermal-service.linaro-generic).
TARGET_BOOT_HAL := default
TARGET_THERMAL_HAL := linaro-libpm

# Inherit from mainline/common
include device/mainline/common/BoardConfigMainlineCommon.mk

# OP-TEE Client & tee-supplicant (isolated REE FS on twinmeta /metadata/tee for early_hal)
$(call soong_config_set,optee_client,cfg_tee_fs_parent_path,/metadata/tee)
$(call soong_config_set,optee_client,cfg_tee_client_load_path,/vendor/lib)
$(call soong_config_set,optee_client,cfg_gp_sockets,true)
$(call soong_config_set,optee_client,rpmb_emu,true)

# A/B
AB_OTA_PARTITIONS := \
    boot \
    vendor_boot \
    system \
    system_ext \
    product \
    vendor \
    vendor_dlkm

# Architecture (MT6789 / Helio G99: 2x Cortex-A76 + 6x Cortex-A55, ARMv8.2-A)
TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-2a-dotprod
TARGET_CPU_ABI := arm64-v8a
TARGET_CPU_VARIANT := cortex-a55

# AVB (dm-verity enforcing with AOSP testkey_rsa2048).
# Explicit chained-vbmeta config, so the vbmeta_system / vbmeta_vendor
# chains named in fstab.mt6789 are actually signed, not just implied
# by BOARD_AVB_ENABLE. There is no recovery partition
# (TARGET_NO_RECOVERY := true below), so there is no
# BOARD_AVB_RECOVERY_* here: the recovery resources live in
# vendor_boot, which is AVB-verified via BOARD_AVB_VENDOR_BOOT_*.
# Per-slot re-sealing after flashing is an on-device step, not a
# build step: avb-reseal.py (android-mainline-bringup skill) rebuilds
# the dm-verity hashtrees in place and re-signs the vbmeta chain
# with this same testkey:
#   avb-reseal.py reseal --slot a \
#     --partitions boot,vendor_boot,dtbo,vendor,vendor_dlkm
BOARD_AVB_ENABLE := true
BOARD_AVB_ALGORITHM := SHA256_RSA2048
BOARD_AVB_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem
# Rollback index locations: every chained partition needs one, and
# each must be a unique int, or Soong fsgen fails at bootstrap with
# "Rollback index location must be an int, got \"\"" (that was the
# CI failure on bf5d05f, which set the rollback indexes but no
# locations). Allocation follows the Pixel/Cuttlefish pattern in
# build/soong/fsgen/vbmeta_partitions.go and build/make/core/Makefile
# (_check-and-set-avb-chain-args requires the location to be defined):
#   1 = vbmeta_system, 2 = boot, 3 = vbmeta_vendor.
# vendor_boot is a fourth chained partition here (its key path is set
# below, so Make/Soong chain it into top-level vbmeta), and this
# device has no init_boot, so 4 is the next free location for it.
BOARD_AVB_BOOT_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem
BOARD_AVB_BOOT_ALGORITHM := SHA256_RSA2048
BOARD_AVB_BOOT_ROLLBACK_INDEX := $(PLATFORM_SECURITY_PATCH_TIMESTAMP)
BOARD_AVB_BOOT_ROLLBACK_INDEX_LOCATION := 2
BOARD_AVB_VENDOR_BOOT_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem
BOARD_AVB_VENDOR_BOOT_ALGORITHM := SHA256_RSA2048
BOARD_AVB_VENDOR_BOOT_ROLLBACK_INDEX := $(PLATFORM_SECURITY_PATCH_TIMESTAMP)
BOARD_AVB_VENDOR_BOOT_ROLLBACK_INDEX_LOCATION := 4
BOARD_AVB_VBMETA_SYSTEM := system system_ext product
BOARD_AVB_VBMETA_SYSTEM_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem
BOARD_AVB_VBMETA_SYSTEM_ALGORITHM := SHA256_RSA2048
BOARD_AVB_VBMETA_SYSTEM_ROLLBACK_INDEX := $(PLATFORM_SECURITY_PATCH_TIMESTAMP)
BOARD_AVB_VBMETA_SYSTEM_ROLLBACK_INDEX_LOCATION := 1
BOARD_AVB_VBMETA_VENDOR := vendor vendor_dlkm odm_dlkm
BOARD_AVB_VBMETA_VENDOR_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem
BOARD_AVB_VBMETA_VENDOR_ALGORITHM := SHA256_RSA2048
BOARD_AVB_VBMETA_VENDOR_ROLLBACK_INDEX := $(PLATFORM_SECURITY_PATCH_TIMESTAMP)
BOARD_AVB_VBMETA_VENDOR_ROLLBACK_INDEX_LOCATION := 3

# Boot Image v4 (booted by Loki v3 [advan_x1_v5 baseline] on lk_a; verified live from
# /dev/disk/by-partlabel/boot_a and vendor_boot_a: kaddr=0x40000000,
# raddr=0x66f00000, dtb_addr=0x47c80000, tags=0x47c80000, pagesize=4096)
BOARD_BOOT_HEADER_VERSION := 4
BOARD_KERNEL_PAGESIZE := 4096
BOARD_KERNEL_BASE := 0x40000000
BOARD_KERNEL_OFFSET := 0x00000000
BOARD_RAMDISK_OFFSET := 0x26f00000
BOARD_DTB_OFFSET := 0x07c80000
BOARD_TAGS_OFFSET := 0x07c80000
BOARD_INCLUDE_DTB_IN_BOOTIMG := true
BOARD_MOVE_RECOVERY_RESOURCES_TO_VENDOR_BOOT := true
BOARD_RAMDISK_USE_LZ4 := true

BOARD_MKBOOTIMG_ARGS += \
    --header_version $(BOARD_BOOT_HEADER_VERSION) \
    --pagesize $(BOARD_KERNEL_PAGESIZE) \
    --base $(BOARD_KERNEL_BASE) \
    --kernel_offset $(BOARD_KERNEL_OFFSET) \
    --ramdisk_offset $(BOARD_RAMDISK_OFFSET) \
    --dtb_offset $(BOARD_DTB_OFFSET) \
    --tags_offset $(BOARD_TAGS_OFFSET)

BOARD_PREBUILT_DTBIMAGE_DIR := $(DEVICE_PATH)/prebuilt-kernel/dtb

# Boot parameters (Stage 2: UART0 serial console -> Loki-Hyp LKCN + ramoops).
# Note: MT6789 LK (lk_a) routes androidboot.* tokens from cmdline into bootconfig
# AND appends its own androidboot.hardware/verifiedbootstate/slot_suffix/vbmeta.*
# into bootconfig. Duplicating any androidboot.* key between cmdline, BOARD_BOOTCONFIG,
# and LK causes Linux xbc_init() to abort with "Failed to parse bootconfig: Value is
# redefined", dropping slot_suffix + force_normal_boot! Keep ONLY kernel params on
# BOARD_KERNEL_CMDLINE and ONLY non-LK-owned androidboot.* keys in BOARD_BOOTCONFIG.
BOARD_KERNEL_CMDLINE := \
    $(MAINLINE_COMMON_KERNEL_PARAMS) \
    earlycon=uart8250,mmio32,0x11002000 \
    console=ttyS0,115200n8 \
    8250.nr_uarts=4 \
    cma=64M \
    bootopt=64S3,32N2,64N2 \
    arm64.nomte \
    ramoops.mem_address=0x48090000 \
    ramoops.mem_size=0xe0000 \
    ramoops.pmsg_size=0x10000 \
    ramoops.console_size=0x40000

BOARD_BOOTCONFIG := \
    $(MAINLINE_COMMON_ANDROIDBOOT_PARAMS)

# Display (1080x2460 @ 480dpi)
TARGET_SCREEN_DENSITY := 480

# Filesystem
TARGET_USERIMAGES_USE_EXT4 := true
TARGET_USERIMAGES_USE_F2FS := true

# Graphics: use minigbm-upstream "generic" platform (NOT all_arm).
# all_arm enables ChromeOS-only -DDRV_MEDIATEK (mediatek.c), which both
# calls out-of-tree DRM_MTK_GEM_CREATE and never calls drmDropMaster() on
# /dev/dri/card0, blocking the composer with EACCES. Mainline mediatek-drm
# uses standard DRM_GEM_DMA_DRIVER_OPS, handled cleanly by INIT_DUMB_DRIVER(mediatek).
$(call soong_config_set,minigbm_upstream,platform,generic)

# Kernel modules (Stage 2 core drivers are built-in =y; vendor_dlkm holds loadable modules)
BOARD_VENDOR_KERNEL_MODULES := $(wildcard $(DEVICE_PATH)/prebuilt-kernel/vendor_dlkm/*.ko)
BOARD_VENDOR_RAMDISK_KERNEL_MODULES_LOAD := $(strip $(shell grep -v '^\#' $(DEVICE_PATH)/configs/modprobe/modules.load.basic))
BOARD_VENDOR_KERNEL_MODULES_LOAD := $(strip $(shell grep -v '^\#' $(DEVICE_PATH)/configs/modprobe/modules.load.normal))
BOARD_DO_NOT_STRIP_VENDOR_MODULES := true

# OTA
TARGET_OTA_ASSERT_DEVICE := x1_mainline,x1,ADVAN_X1,advan_x1

# Partitions (verified live via blockdev --getsize64 on Advan X1)
BOARD_BOOTIMAGE_PARTITION_SIZE := 67108864
BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 67108864
BOARD_DTBOIMG_PARTITION_SIZE := 8388608
BOARD_FLASH_BLOCK_SIZE := 262144

BOARD_USES_METADATA_PARTITION := true
BOARD_USES_VENDOR_DLKMIMAGE := true

BOARD_SUPER_PARTITION_SIZE := 19327352832
BOARD_SUPER_PARTITION_GROUPS := main
BOARD_MAIN_SIZE := 19323158528
BOARD_MAIN_PARTITION_LIST := \
    system \
    system_ext \
    product \
    vendor \
    vendor_dlkm \
    odm_dlkm

BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_SYSTEM_EXTIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_PRODUCTIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_VENDOR_DLKMIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_ODM_DLKMIMAGE_FILE_SYSTEM_TYPE := ext4

TARGET_COPY_OUT_SYSTEM_EXT := system_ext
TARGET_COPY_OUT_PRODUCT := product
TARGET_COPY_OUT_VENDOR := vendor
TARGET_COPY_OUT_VENDOR_DLKM := vendor_dlkm
TARGET_COPY_OUT_ODM_DLKM := odm_dlkm

# Platform
TARGET_BOARD_PLATFORM := mt6789

# Properties
TARGET_VENDOR_PROP += $(DEVICE_PATH)/properties/vendor.prop

# Recovery
TARGET_NO_RECOVERY := true
ifeq ($(TARGET_ADVAN_X1_TWIN_STORAGE),true)
TARGET_RECOVERY_FSTAB := $(DEVICE_PATH)/configs/fstab/fstab.mt6789.twin
else
TARGET_RECOVERY_FSTAB := $(DEVICE_PATH)/configs/fstab/fstab.mt6789
endif
TARGET_RECOVERY_PIXEL_FORMAT := RGBX_8888
TARGET_RECOVERY_UI_MARGIN_HEIGHT := 100

# SELinux
BOARD_VENDOR_SEPOLICY_DIRS += \
    $(DEVICE_PATH)/sepolicy/vendor
