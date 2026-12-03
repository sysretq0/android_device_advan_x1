// Minimal stand-in for packages/modules/Connectivity's BPF syscall wrappers.
// libhealthloop only calls retrieveProgram() from this header. The recovery
// build does not need real BPF program loading, so return an invalid fd.
#pragma once

namespace android {
namespace bpf {

inline int retrieveProgram(const char* /* pathname */) {
    return -1;
}

}  // namespace bpf
}  // namespace android
