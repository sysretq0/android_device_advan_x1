//! Empty crate used by the minimal-tree Rust stubs.
//!
//! The stubs exist only to satisfy Soong module references in the reduced
//! recovery tree. Two of them are pulled into bionic libc with `no_stdlibs`,
//! so the crate is `#![no_std]`; the crate doc keeps `-D missing-docs` happy.
#![no_std]
