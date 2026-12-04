#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

DEVICE_PATH := device/advan/x1_mainline

# Stage 7 (2026-12-04): TARGET_INITIAL_BRINGUP removed. mainline/common
# now picks its mature defaults (SELinux enforcing, audit on, suspend on,
# default-aidl health, no root console / early adbd / fbkeyboard).
# The graphics stack is set explicitly here, so a local build matches CI,
# which previously supplied these same values as environment overrides:
#   mesa EGL, no Vulkan, minigbm-upstream allocator, drm_hwcomposer.
# This also unlocks the panel's 90/120 Hz modes: the bringup defaults
# (SwiftShader + drmfb-composer) only ever drove the preferred 60 Hz mode.
# Note: whether Loki forces SELinux permissive anyway is unverified in-tree;
# check `getenforce` on-device after flashing, do not assume it.
TARGET_GRAPHICS := mesa
TARGET_GRAPHICS_EGL := mesa
TARGET_GRAPHICS_VULKAN := none
TARGET_GRAPHICS_ALLOCATOR_HAL := minigbm-upstream
TARGET_GRAPHICS_COMPOSER_HAL := drm_hwcomposer

# Safe dual-boot storage default during bringup:
#   true  (default): isolated twinmeta + twindata on slot _a (stock slot _b untouched)
#   false:           pristine stock metadata + userdata
TARGET_ADVAN_X1_TWIN_STORAGE ?= true

# A/B & Dynamic Partitions
AB_OTA_UPDATER := true
PRODUCT_USE_DYNAMIC_PARTITIONS := true

AB_OTA_POSTINSTALL_CONFIG += \
    FILESYSTEM_TYPE_system=ext4 \
    FILESYSTEM_TYPE_vendor=ext4

# Shipping API level & VINTF
TARGET_FOLLOWS_LATEST_SHIPPING_API_LEVEL := true
TARGET_FOLLOWS_LATEST_VINTF_TARGET_LEVEL := true
PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS := false

# Hardware-backed security via OSS OP-TEE (suppresses non-secure KeyMint/Gatekeeper)
TARGET_SUPPORTS_HARDWARE_BACKED_SECURITY := true

# Inherit from mainline/common
$(call inherit-product, device/mainline/common/mainline_common.mk)

# Inherit staged hardware firmware blobs (empty until Stage 6)
$(call inherit-product-if-exists, vendor/advan/x1_mainline/firmware-vendor.mk)

# AAPT / Screen (1080x2460 @ 480dpi)
PRODUCT_AAPT_CONFIG := normal xxhdpi
PRODUCT_AAPT_PREF_CONFIG := xxhdpi
TARGET_SCREEN_WIDTH := 1080
TARGET_SCREEN_HEIGHT := 2460

# Dalvik heap (8 GiB RAM)
$(call inherit-product, frameworks/native/build/phone-xhdpi-6144-dalvik-heap.mk)

# Scoped Storage (supported by AOSP android-mainline ACK)
$(call inherit-product, $(SRC_TARGET_DIR)/product/emulated_storage.mk)

# Boot control, fastbootd, recovery F2FS tools, and interactive shell/CLI
PRODUCT_PACKAGES += \
    android.hardware.boot-service.default \
    android.hardware.boot-service.default_recovery \
    make_f2fs.recovery \
    fsck.f2fs.recovery \
    sh.recovery \
    toybox_recovery

# Init, ueventd, fstab, modprobe
# The single fstab module's source is selected by CI for twin/pristine storage.
PRODUCT_PACKAGES += \
    fstab.mt6789 \
    fstab.mt6789.vendor_ramdisk

PRODUCT_PACKAGES += \
    init.mt6789.rc \
    init.recovery.mt6789.rc \
    recovery_udc_init \
    ueventd.mt6789.rc \
    modules.load.basic \
    modules.load.normal \
    zram.rc

# OSS OP-TEE TEE stack (libteec + tee-supplicant + KeyMint + Gatekeeper AIDL HALs)
PRODUCT_PACKAGES += \
    libteec \
    tee-supplicant \
    android.hardware.security.keymint-service.optee \
    android.hardware.gatekeeper-service.optee

# Same OP-TEE stack in recovery (vendor_boot ramdisk), so recovery can
# use the same TEE as vendor instead of lagging behind it: tee-supplicant
# + KeyMint + Gatekeeper + libteec, started by init.recovery.mt6789.rc.
# The .recovery variants exist because tee/keymaster and
# tee/gatekeeper set recovery_available: true, and the recovery patches
# add recovery_available to the rest of the dependency closure
# (upstream has none of it): patches/optee-client-recovery.patch for
# libteec / tee-supplicant, hardware-interfaces-security-recovery.patch
# for the keymint/rkp/secureclock/sharedsecret/gatekeeper NDK backends,
# system-keymaster-recovery.patch for libkeymint and its support libs,
# system-libcppbor-recovery.patch for libcppbor, and
# system-gatekeeper-recovery.patch for libgatekeeper.
PRODUCT_PACKAGES += \
    libteec.recovery \
    tee-supplicant.recovery \
    android.hardware.security.keymint-service.optee.recovery \
    android.hardware.gatekeeper-service.optee.recovery

# Core hardware + Stage 6d IIO sensor + telephony/IMS feature descriptors:
# Android 17 SystemUI MobileConnectionsRepository eagerly injects ImsManager
# and CarrierConfigManager via Dagger; without telephony.subscription +
# telephony.ims features, SystemServiceRegistry returns null and SystemUI
# crash-loops every 500ms, preventing KeyguardService/bootanim exit.
PRODUCT_COPY_FILES += \
    frameworks/native/data/etc/handheld_core_hardware.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/handheld_core_hardware.xml \
    frameworks/native/data/etc/android.hardware.sensor.accelerometer.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.sensor.accelerometer.xml \
    frameworks/native/data/etc/android.hardware.sensor.compass.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.sensor.compass.xml \
    frameworks/native/data/etc/android.hardware.sensor.gyroscope.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.sensor.gyroscope.xml \
    frameworks/native/data/etc/android.hardware.sensor.light.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.sensor.light.xml \
    frameworks/native/data/etc/android.hardware.sensor.proximity.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.sensor.proximity.xml \
    frameworks/native/data/etc/android.hardware.telephony.subscription.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.telephony.subscription.xml \
    frameworks/native/data/etc/android.hardware.telephony.ims.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.hardware.telephony.ims.xml

# Lineage light HAL: scan /sys/class/backlight/ automatically (pwm-backlight)
TARGET_LIGHT_HAL_SCAN_FOR_BACKLIGHT_DEVICES ?= true

# Mainline sensors HAL: keep C++ IIO/input/mock backends only (avoid Kotlin settings APK)
TARGET_SENSORS_HAL_MAINLINE_VIRTUAL_BACKEND ?= false

# Audio policy XML for default-aidl (primary + r_submix, no BT/USB dependency yet)
ifeq ($(TARGET_AUDIO_HAL),default-aidl)
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/configs/audio/audio_policy_configuration.xml:$(TARGET_COPY_OUT_VENDOR)/etc/audio_policy_configuration.xml \
    frameworks/av/services/audiopolicy/config/r_submix_audio_policy_configuration.xml:$(TARGET_COPY_OUT_VENDOR)/etc/r_submix_audio_policy_configuration.xml \
    frameworks/av/services/audiopolicy/config/audio_policy_volumes.xml:$(TARGET_COPY_OUT_VENDOR)/etc/audio_policy_volumes.xml \
    frameworks/av/services/audiopolicy/config/default_volume_tables.xml:$(TARGET_COPY_OUT_VENDOR)/etc/default_volume_tables.xml
endif

# Stage 6c Mainline ALSA UCM2 profiles for mt6789-mt6366 (without BT audio provider yet)
ifeq ($(TARGET_AUDIO_HAL),mainline)
TARGET_AUDIO_MAINLINE_UCM_PROFILES ?= none
$(call soong_config_set_bool,mainline_audio,disable_bluetooth,true)
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/configs/audio/ucm2/MediaTek/mt6789-mt6366/mt6789-mt6366.conf:$(TARGET_COPY_OUT_VENDOR)/etc/alsa/ucm2/MediaTek/mt6789-mt6366/mt6789-mt6366.conf \
    $(DEVICE_PATH)/configs/audio/ucm2/MediaTek/mt6789-mt6366/HiFi.conf:$(TARGET_COPY_OUT_VENDOR)/etc/alsa/ucm2/MediaTek/mt6789-mt6366/HiFi.conf \
    $(DEVICE_PATH)/configs/audio/ucm2/MediaTek/mt6789-mt6366/VoiceCall.conf:$(TARGET_COPY_OUT_VENDOR)/etc/alsa/ucm2/MediaTek/mt6789-mt6366/VoiceCall.conf \
    $(DEVICE_PATH)/configs/audio/ucm2/MediaTek/mt6789-mt6366/mt6789-mt6366.conf:$(TARGET_COPY_OUT_VENDOR)/etc/alsa/ucm2/conf.d/mt6789-mt6366/mt6789-mt6366.conf
endif

# Soong namespaces
PRODUCT_SOONG_NAMESPACES += \
    $(DEVICE_PATH)
