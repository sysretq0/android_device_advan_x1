// Minimal stand-in for rustc-demangle-capi's C API. The reduced recovery tree
// does not link the Rust demangler; returning null makes libunwindstack fall
// back to the original mangled symbol name.
#pragma once

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

char *rustc_demangle(const char *mangled, char *out, size_t *len, int *status);

#ifdef __cplusplus
}
#endif
