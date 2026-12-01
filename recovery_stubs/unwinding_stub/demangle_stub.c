#include "rustc_demangle.h"

// The recovery build does not need Rust symbol demangling. Returning null
// tells libunwindstack's Demangle() to use the original mangled name.
char *rustc_demangle(const char *mangled, char *out, size_t *len, int *status) {
    (void)mangled;
    (void)out;
    if (len) {
        *len = 0;
    }
    if (status) {
        *status = -3;  // invalid mangled name
    }
    return 0;
}
