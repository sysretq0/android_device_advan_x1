//! Global allocator supplied to bionic's generated Rust static library.
//!
//! The real AOSP `liblibc_alloc_rust` crate routes Rust `alloc` through libc
//! malloc/free. This stub does the same so `librustlibs.a` links without std.

#![no_std]

use core::alloc::{GlobalAlloc, Layout};

extern "C" {
    fn malloc(size: usize) -> *mut u8;
    fn free(ptr: *mut u8);
    fn realloc(ptr: *mut u8, size: usize) -> *mut u8;
}

struct BionicAllocator;

// SAFETY: malloc/free/realloc from bionic satisfy the GlobalAlloc contract;
// allocations are always non-null-or-OOM and alignment is naturally satisfied.
unsafe impl GlobalAlloc for BionicAllocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        // SAFETY: malloc accepts any size and returns an appropriately aligned
        // pointer or null on OOM.
        unsafe { malloc(layout.size()) }
    }

    unsafe fn dealloc(&self, ptr: *mut u8, _layout: Layout) {
        // SAFETY: ptr came from this allocator's alloc/realloc and is non-null.
        unsafe { free(ptr) }
    }

    unsafe fn realloc(&self, ptr: *mut u8, _layout: Layout, new_size: usize) -> *mut u8 {
        // SAFETY: ptr came from this allocator's alloc; realloc preserves the
        // original alignment and returns null on failure.
        unsafe { realloc(ptr, new_size) }
    }
}

#[global_allocator]
static ALLOCATOR: BionicAllocator = BionicAllocator;
