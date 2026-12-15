// SPDX-License-Identifier: GPL-2.0-only

//! Built-in implementation of the five functions declared in linux/range.h.
//!
//! C callers provide exclusive access for each call. Counts are nonnegative,
//! and the prefix fits in the allocation. Only append and merge may receive
//! uninitialized spare capacity. No borrow survives a call.

use core::ffi::{c_int, c_void};
use core::slice;
use kernel::bindings::{self, range as Range};

// Match the C diagnostic's __func__ prefix.
const __LOG_PREFIX: &[u8] = b"subtract_range\0";
const EMPTY: Range = Range { start: 0, end: 0 };

/// # Safety
/// `base` must provide `capacity` writable slots when appending.
#[no_mangle]
unsafe extern "C" fn add_range(
    base: *mut Range,
    capacity: c_int,
    count: c_int,
    start: u64,
    end: u64,
) -> c_int {
    if start >= end || count >= capacity {
        return count;
    }

    // SAFETY: The nonnegative index is in bounds. Do not read the old slot.
    unsafe { base.add(count as usize).write(Range { start, end }) };
    count + 1
}

/// # Safety
/// As for `add_range`, with the first `count` slots initialized and readable.
#[no_mangle]
unsafe extern "C" fn add_range_with_merge(
    base: *mut Range,
    capacity: c_int,
    mut count: c_int,
    mut start: u64,
    mut end: u64,
) -> c_int {
    if start >= end {
        return count;
    }

    if count > 0 {
        // SAFETY: Only the initialized, exclusively held prefix is borrowed.
        let slots = unsafe { slice::from_raw_parts_mut(base, count as usize) };
        let mut i = 0;
        while i < count as usize {
            let old = slots[i];
            if old.end == 0 || old.start.max(start) > old.end.min(end) {
                i += 1;
                continue;
            }
            start = start.min(old.start);
            end = end.max(old.end);
            // Recheck the shifted element, but never revisit earlier entries.
            slots.copy_within(i + 1..count as usize, i);
            count -= 1;
            slots[count as usize] = EMPTY;
        }
    }

    // SAFETY: Merging only shrinks the prefix. Its borrow has ended.
    unsafe { add_range(base, capacity, count, start, end) }
}

/// # Safety
/// `base` must provide `capacity` exclusively held, initialized slots.
#[no_mangle]
unsafe extern "C" fn subtract_range(base: *mut Range, capacity: c_int, start: u64, end: u64) {
    if start >= end || capacity == 0 {
        return;
    }

    // SAFETY: The caller initializes the entire array, including holes.
    let slots = unsafe { slice::from_raw_parts_mut(base, capacity as usize) };
    for i in 0..slots.len() {
        let old = slots[i];
        if old.end == 0 {
            continue;
        }
        if start <= old.start {
            if end >= old.end {
                slots[i] = EMPTY;
            } else if end > old.start {
                slots[i].start = end;
            }
        } else if end >= old.end {
            if start < old.end {
                slots[i].end = start;
            }
        } else {
            if let Some(spare) = slots.iter_mut().find(|slot| slot.end == 0) {
                *spare = Range {
                    start: end,
                    end: old.end,
                };
            } else {
                kernel::pr_err!("run out of slot in ranges\n");
            }
            // Even a failed split commits the left fragment.
            slots[i].end = start;
        }
    }
}

/// # Safety
/// `sort()` must supply two aligned, initialized elements of the prefix.
unsafe extern "C" fn cmp_range(a: *const c_void, b: *const c_void) -> c_int {
    // SAFETY: Both inputs are readable for the duration of the callback.
    unsafe {
        (*a.cast::<Range>())
            .start
            .cmp(&(*b.cast::<Range>()).start) as c_int
    }
}

/// # Safety
/// `base` must provide `count` exclusively held, initialized slots.
#[no_mangle]
unsafe extern "C" fn sort_range(base: *mut Range, count: c_int) {
    if count < 2 {
        return;
    }
    // SAFETY: sort() operates synchronously on exactly this prefix and calls
    // cmp_range with pointers to its elements. No Rust borrow is live here.
    unsafe {
        bindings::sort(
            base.cast(),
            count as usize,
            size_of::<Range>(),
            Some(cmp_range),
            None,
        )
    };
}

/// # Safety
/// `base` must provide `capacity` exclusively held, initialized slots.
#[no_mangle]
unsafe extern "C" fn clean_sort_range(base: *mut Range, capacity: c_int) -> c_int {
    if capacity == 0 {
        return 0;
    }
    // SAFETY: The caller initializes the entire array, including holes.
    let slots = unsafe { slice::from_raw_parts_mut(base, capacity as usize) };
    let mut count = 0;
    let mut tail = slots.len();
    while count < tail {
        if slots[count].end != 0 {
            count += 1;
            continue;
        }
        tail -= 1;
        if slots[tail].end != 0 {
            slots[count] = slots[tail];
            slots[tail] = EMPTY;
            count += 1;
        }
    }
    // SAFETY: Compaction leaves exactly `count` initialized entries in the
    // prefix, bounded by the original c_int capacity. The borrow has ended.
    unsafe { sort_range(base, count as c_int) };
    count as c_int
}
