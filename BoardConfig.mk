#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

USES_DEVICE_ADVAN_X1 := true

DEVICE_PATH := device/advan/x1

# Initial bring-up toggle (set TARGET_INITIAL_BRINGUP=true in env for stage 1-4:
# enables early_adbd, root console, swiftshader, cuttlefish health, permissive SELinux)
TARGET_INITIAL_BRINGUP ?= false

# Prebuilt kernel (from sysretq0/advan-x1-android-mainline CI via scripts/fetch-kernel.sh)
TARGET_PREBUILT_KERNEL ?= $(DEVICE_PATH)/prebuilt-kernel/Image.gz
TARGET_KERNEL_MIXED_MODE ?= false

# Inherit from mainline/common
include device/mainline/common/BoardConfigMainlineCommon.mk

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

# AVB (unlocked bootloader bring-up; flags=3 disables verification)
BOARD_AVB_ENABLE := true
BOARD_AVB_MAKE_VBMETA_IMAGE_ARGS += --flags 3

# Bootloader & Boot Image v4 (matches pristine Advan X1 boot.img & vendor_boot.img)
BOARD_BOOT_HEADER_VERSION := 4
BOARD_KERNEL_PAGESIZE := 4096
BOARD_KERNEL_BASE := 0x40000000
BOARD_RAMDISK_OFFSET := 0x26f00000
BOARD_DTB_OFFSET := 0x07c80000
BOARD_INCLUDE_DTB_IN_BOOTIMG := true
BOARD_MOVE_RECOVERY_RESOURCES_TO_VENDOR_BOOT := true
BOARD_RAMDISK_USE_LZ4 := true

BOARD_MKBOOTIMG_ARGS += \
    --header_version $(BOARD_BOOT_HEADER_VERSION) \
    --pagesize $(BOARD_KERNEL_PAGESIZE) \
    --base $(BOARD_KERNEL_BASE) \
    --ramdisk_offset $(BOARD_RAMDISK_OFFSET) \
    --dtb_offset $(BOARD_DTB_OFFSET)

BOARD_PREBUILT_DTBIMAGE_DIR := $(DEVICE_PATH)/prebuilt-kernel/dtb

# Boot parameters
BOARD_KERNEL_CMDLINE := \
    $(MAINLINE_COMMON_KERNEL_PARAMS) \
    console=tty0 \
    8250.nr_uarts=4 \
    cma=64M \
    bootopt=64S3,32N2,64N2 \
    arm64.nomte \
    ramoops.mem_address=0x48090000 \
    ramoops.mem_size=0xe0000 \
    ramoops.pmsg_size=0x10000 \
    ramoops.console_size=0x40000

BOARD_BOOTCONFIG := \
    $(MAINLINE_COMMON_ANDROIDBOOT_PARAMS) \
    androidboot.hardware=mt6789 \
    androidboot.boot_devices=soc/11270000.ufshci \
    androidboot.usbcontroller=11200000.usb

# Display (1080x2460 120 Hz Chipone ICNL9922C)
TARGET_SCREEN_DENSITY := 480

# Filesystem
TARGET_USERIMAGES_USE_EXT4 := true
TARGET_USERIMAGES_USE_F2FS := true

# Graphics (Mesa Panfrost GLES + PanVK Vulkan for Arm Mali-G57 MC2)
BOARD_MESA3D_GALLIUM_DRIVERS += \
    panfrost
BOARD_MESA3D_VULKAN_DRIVERS += \
    panfrost

# Minigbm fallback (used when TARGET_GRAPHICS=swiftshader)
$(call soong_config_set,minigbm_upstream,platform,all_arm)

# Kernel modules (all core boot drivers are built-in =y; vendor_dlkm holds loadable modules)
BOARD_VENDOR_KERNEL_MODULES := $(wildcard $(DEVICE_PATH)/prebuilt-kernel/vendor_dlkm/*.ko)
BOARD_VENDOR_KERNEL_MODULES_LOAD := $(strip $(shell grep -v '^\#' $(DEVICE_PATH)/configs/modprobe/modules.load.normal))
BOARD_DO_NOT_STRIP_VENDOR_MODULES := true

# OTA
TARGET_OTA_ASSERT_DEVICE := x1,ADVAN_X1,advan_x1

# Partitions (verified against pristine MT6789_Android_scatter.txt)
BOARD_BOOTIMAGE_PARTITION_SIZE := 67108864
BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 67108864
BOARD_DTBOIMG_PARTITION_SIZE := 8388608
BOARD_FLASH_BLOCK_SIZE := 262144

BOARD_USES_METADATA_PARTITION := true
BOARD_USES_VENDOR_DLKMIMAGE := true

BOARD_SUPER_PARTITION_SIZE := 9663676416
BOARD_SUPER_PARTITION_GROUPS := main
BOARD_MAIN_SIZE := 9659482112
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

# SELinux
BOARD_VENDOR_SEPOLICY_DIRS += \
    $(DEVICE_PATH)/sepolicy/vendor
