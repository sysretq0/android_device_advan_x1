#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

# Inherit from those products. Most specific first.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# Inherit some common Lineage stuff.
$(call inherit-product, vendor/lineage/config/common_full_phone.mk)

# Inherit from device
$(call inherit-product, device/advan/x1/device.mk)

PRODUCT_NAME := lineage_advan_x1
PRODUCT_DEVICE := x1
PRODUCT_BRAND := ADVAN
PRODUCT_MANUFACTURER := ADVAN
PRODUCT_MODEL := ADVAN X1
