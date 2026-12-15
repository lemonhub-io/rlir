// SPDX-License-Identifier: GPL-2.0-only

//! Built-in replacements for pure address-space calculations in
//! kernel/resource.c.
//!
//! These units only read caller-owned descriptors. They do not take locks,
//! allocate, sleep, or retain any pointer after the call.

use kernel::bindings::{resource, resource_size_t, IORESOURCE_SIZEALIGN, IORESOURCE_STARTALIGN};

/// # Safety
/// `res` must be non-null, aligned, initialized, and valid for reads for the
/// duration of the call. Exclusive access is not required.
#[no_mangle]
unsafe extern "C" fn resource_alignment(res: *const resource) -> resource_size_t {
    // SAFETY: The caller guarantees a readable descriptor; only shared reads
    // occur and no reference is retained.
    let desc = unsafe { &*res };
    let mask = (IORESOURCE_SIZEALIGN | IORESOURCE_STARTALIGN) as usize;
    let kind = desc.flags & mask;

    // Keep the header's resource_size() arithmetic, including its wrap.
    if kind == IORESOURCE_SIZEALIGN as usize {
        desc.end.wrapping_sub(desc.start).wrapping_add(1)
    } else if kind == IORESOURCE_STARTALIGN as usize {
        desc.start
    } else {
        0
    }
}
