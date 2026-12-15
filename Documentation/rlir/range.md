<!-- SPDX-License-Identifier: GPL-2.0-only -->

# Range unit: review record

The baseline is `0c2bc7e77f8a46125d6da37a048612fe7dd4be24`. Its `kernel/`
file list contains 754 paths. Recreate it with `git ls-tree -r --name-only
0c2bc7e77f8a46125d6da37a048612fe7dd4be24 -- kernel/`. The SHA-256 of the
newline-terminated output is
`3251d37e65a3b69dffe8cdfd0a8b61665397870ffb8b9f9428f4b7fe8f4ae7ac`.
Only `kernel/range.c` is assigned to this unit. Other paths remain unclassified.

## Memory contract

The declarations in `include/linux/range.h` are authoritative. The Rust object
uses the bindgen layout of `struct range` and the C ABI; it takes no ownership
of storage. The caller supplies nonnegative counts, a prefix no longer than
capacity, and exclusive access to the affected array for the call. A nonempty
access requires a non-null, aligned pointer into a single live allocation large
enough for the indicated slots. No pointer or callback is retained. Zero-sized
operations do not construct slices. No in-tree caller needs a null array.

| Operation | Required initialized extent | May write |
| --- | --- | --- |
| Append | None | Next slot only, if valid and not full |
| Merge | Both fields of every prefix slot | Prefix and at most one new slot |
| Subtract and compact | Both fields of every slot, including holes | Entire capacity |
| Sort | Both fields of every prefix slot | Prefix only |

The full-array slice requires initialized `start` even in an empty slot. The C
algorithm can skip that field. This restriction is justified by the callers
below, not by `end == 0` alone. Revisit it before enabling a caller that only
initializes the sentinel. `sort()` is synchronous; its callback reads aligned
`u64` starts and imposes no tie-breaker. None of these operations allocates,
sleeps, or requires a running scheduler.

## Baseline callers

| Source | Storage, bounds, and ownership |
| --- | --- |
| `arch/x86/mm/init.c` | `pfn_mapped` is a zero-initialized array of `E820_MAX_ENTRIES` slots. Early mapping code carries the returned prefix length through merge and compaction. |
| `arch/x86/kernel/cpu/mtrr/cleanup.c` | Boot-time MTRR cleanup clears the `RANGE_NUM` arrays `range` and `range_new` before use. `x86_get_mtrr_mem_range()` updates the prefix by merge, subtracts across capacity, then compacts. Seed entries set both endpoints. |
| `arch/x86/pci/amd_bus.c` | The local `RANGE_NUM` array is cleared before each I/O or memory pass. Append seeds slot zero and subtraction uses the full local array. |
| `arch/arm/mm/pmsa-v8.c` | Static `__initdata` arrays `mem` and `io` start zeroed. Capacity comes from `ARRAY_SIZE`. This architecture retains C. |

The baseline has no direct in-tree caller of `sort_range` outside its definition.
The KUnit caller supplies its own stack storage and explicitly exercises prefix
sorting. It first appends into unwritten storage; every subsequent full-capacity
operation uses slots initialized by the test or a preceding operation.

## Behavioral review

- Invalid endpoints are a no-op. Adjacent endpoints merge. The overlapping
  left shift must recheck the shifted entry without restarting the scan.
- Subtraction searches from slot zero for each split. Failure to find space
  emits the original error and discards the right fragment. This intentional
  diagnostic is not a kernel warning.
- Compaction draws from the back and clears moved-from slots. The remaining
  prefix is sorted by unsigned start, not by end or by subtraction of keys.
- Interval notation here applies only to these routines. Do not change the
  inclusive length or overlap helpers in the header.

The shared test is `kernel/tests/range_kunit.c`. Its explicit expected fields
are independent of either provider. It does not establish absence of invalid
reads, exercise every boot caller, or cover all endpoint and aliasing cases.

## Implementation review

Performed by the implementing assistant against `kernel/range_rs.rs`; a
maintainer still has to confirm it.

- **Bounds.** Every index is inside the slice created for the operation, and
  merging only shortens a prefix whose slice keeps its original length, so the
  slot cleared after each merge is the same stale slot the C loop clears.
  `copy_within(i + 1..count, i)` requires `i < count`, which the loop condition
  provides.
- **Panics.** Compaction and merge use checked indexing and slicing. Those
  checks compile to `panic_bounds_check` and `slice_index_fail` calls that are
  unreachable while the caller contract holds. A caller that violates the
  contract panics rather than corrupting memory; that choice is deliberate and
  should be revisited if an unvalidated caller appears.
- **Order.** Subtraction keeps the C evaluation order, including the failure
  path that logs, discards the right fragment, and still truncates the left
  fragment. Merge rechecks the shifted entry without revisiting earlier ones.
- **Arithmetic.** Counts are bounded by the `c_int` capacity and never
  subtracted below zero; endpoint values are only compared and stored, so no
  wrapping semantics are needed. `sort()` receives a prefix length of at least
  two, and `size_of::<Range>()` is the C element size by layout.
- **Comparison builds.** The two selected configurations differ only in
  `CONFIG_RLIR_RANGE`, confirmed with `diff -u` of the resolved `.config`
  files. Both providers booted and passed the same case, including the
  capacity diagnostic.
