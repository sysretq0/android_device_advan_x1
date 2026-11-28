#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

PRODUCT_MAKEFILES := \
    $(LOCAL_DIR)/aosp_x1_mainline.mk \
    $(LOCAL_DIR)/lineage_x1_mainline.mk

$(foreach build_type, user userdebug eng, \
    $(eval COMMON_LUNCH_CHOICES += aosp_x1_mainline-$(build_type)) \
    $(eval COMMON_LUNCH_CHOICES += lineage_x1_mainline-$(build_type)))
