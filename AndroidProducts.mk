#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

PRODUCT_MAKEFILES := \
    $(LOCAL_DIR)/aosp_advan_x1.mk \
    $(LOCAL_DIR)/lineage_advan_x1.mk

$(foreach build_type, user userdebug eng, \
    $(eval COMMON_LUNCH_CHOICES += aosp_advan_x1-$(build_type)) \
    $(eval COMMON_LUNCH_CHOICES += lineage_advan_x1-$(build_type)))
