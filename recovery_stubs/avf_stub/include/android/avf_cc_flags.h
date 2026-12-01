// Minimal stand-in for packages/modules/Virtualization's AVF build flags.
// The reduced recovery tree has no AVF/vendor-modules support, so both flags
// are disabled.
#pragma once

namespace android {
namespace virtualization {

inline bool IsOpenDiceChangesFlagEnabled() {
    return false;
}

inline bool IsVendorModulesFlagEnabled() {
    return false;
}

}  // namespace virtualization
}  // namespace android
