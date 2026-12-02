//
// SPDX-FileCopyrightText: The LineageOS Project
// SPDX-License-Identifier: Apache-2.0
//
// Discover the mainline MUSB UDC device dynamically (musb-hdrc.N.auto)
// and set sys.usb.controller for ConfigFS ADB, sideload, and fastbootd
// in recovery without depending on /system/bin/sh.
//

#include <dirent.h>
#include <unistd.h>

#include <string>

#include <android-base/properties.h>

namespace {

constexpr const char* kUdcDir = "/sys/class/udc";
constexpr int kMaxAttempts = 30;
constexpr useconds_t kRetryDelayUs = 100000;

std::string FindFirstUdc() {
    DIR* dir = opendir(kUdcDir);
    if (!dir) {
        return {};
    }
    std::string result;
    while (struct dirent* ent = readdir(dir)) {
        if (ent->d_name[0] == '.') {
            continue;
        }
        result = ent->d_name;
        break;
    }
    closedir(dir);
    return result;
}

}  // namespace

int main() {
    for (int i = 0; i < kMaxAttempts; ++i) {
        std::string udc = FindFirstUdc();
        if (!udc.empty()) {
            android::base::SetProperty("sys.usb.controller", udc);
            return 0;
        }
        usleep(kRetryDelayUs);
    }
    return 0;
}
