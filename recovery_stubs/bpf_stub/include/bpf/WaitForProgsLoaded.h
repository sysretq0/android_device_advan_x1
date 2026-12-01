// Minimal stand-in for packages/modules/Connectivity's WaitForProgsLoaded.h.
// Recovery does not wait for vendor BPF programs to load.
#pragma once

namespace android {
namespace bpf {

inline void waitForProgsLoaded() {}

}  // namespace bpf
}  // namespace android
