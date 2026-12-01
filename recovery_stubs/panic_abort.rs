//! Panic handler supplied to bionic's generated Rust static library.
//!
//! The real AOSP `libbionic_panic_abort` crate provides this lang item so
//! `libc`'s `librustlibs.a` can link with `panic=abort` and `no_stdlibs`.

#![no_std]

use core::panic::PanicInfo;

extern "C" {
    fn abort() -> !;
}

#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    // SAFETY: abort() has no preconditions and never returns.
    unsafe { abort() }
}
